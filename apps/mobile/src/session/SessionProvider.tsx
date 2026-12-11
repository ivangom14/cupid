import AsyncStorage from '@react-native-async-storage/async-storage';
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';

import { useRepositories } from '@/data/DataSourceProvider';
import { clearScope, scopeId, scopedKey } from '@/data/storageScope';
import type { StorageScope } from '@/domain/auth/types';
import {
  choiceFromRoles,
  isRole,
  rolesFromChoice,
  type EvaluationVerdict,
  type ModeChoice,
  type Role,
} from '@/domain';

export const ROLES_STORAGE_KEY = 'roles.v1';
export const ACTIVITY_STORAGE_KEY = 'activity.v1';
export const ONBOARDING_STORAGE_KEY = 'onboarding.v1';

/** Actividad local derivada del registro por par (nunca se puede duplicar). */
export interface Activity {
  evaluated: number;
  /** ¡Flechazos! enviados. */
  fit: number;
  noFit: number;
}

/**
 * Registro persistido: un veredicto por par. Los datos de la Fase 1B con «dudas» (`unsure`) o
 * contador de saltos se IGNORAN al leer (no se convierten en votos negativos).
 */
interface Ledger {
  verdicts: Record<string, EvaluationVerdict>;
}

const EMPTY_LEDGER: Ledger = { verdicts: {} };

interface SessionValue {
  /** false hasta que se han leído todas las claves persistidas (y, en cuentas, los roles del servidor). */
  ready: boolean;
  /** Cuentas: los roles del servidor no se han podido leer (hay «Reintentar» con `reloadRoles`). */
  rolesError: boolean;
  reloadRoles: () => void;
  roles: Role[];
  mode: ModeChoice | null;
  activity: Activity;
  /** = activity.evaluated (compatibilidad). */
  evaluationsThisSession: number;
  /** Veredicto local por par (para no volver a mostrar pares ya evaluados tras recargar). */
  verdicts: Readonly<Record<string, EvaluationVerdict>>;
  onboardingSeen: boolean;
  setMode: (choice: ModeChoice) => Promise<void>;
  /** Roles independientes; se ignora una lista vacía o inválida. */
  setRoles: (roles: Role[]) => Promise<void>;
  recordVerdict: (pairId: string, verdict: EvaluationVerdict) => void;
  markOnboardingSeen: () => Promise<void>;
  resetDemo: () => Promise<void>;
}

const SessionContext = createContext<SessionValue | null>(null);

const rolesFromFlagsLocal = (flags: { cupid: boolean; seeking: boolean }): Role[] => [
  ...(flags.cupid ? (['cupid'] as const) : []),
  ...(flags.seeking ? (['candidate'] as const) : []),
];

const isVerdict = (v: unknown): v is EvaluationVerdict => v === 'fit' || v === 'no_fit';

async function loadRoles(scope: StorageScope): Promise<Role[]> {
  try {
    const raw = await AsyncStorage.getItem(scopedKey(scope, ROLES_STORAGE_KEY));
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    const roles = parsed.filter(isRole);
    return choiceFromRoles(roles) ? roles : [];
  } catch {
    return [];
  }
}

async function loadLedger(scope: StorageScope): Promise<Ledger> {
  try {
    const raw = await AsyncStorage.getItem(scopedKey(scope, ACTIVITY_STORAGE_KEY));
    if (!raw) return EMPTY_LEDGER;
    const parsed = JSON.parse(raw) as { verdicts?: unknown } | null;
    const verdicts: Record<string, EvaluationVerdict> = {};
    if (parsed && typeof parsed.verdicts === 'object' && parsed.verdicts !== null) {
      // Solo fit/no_fit: los antiguos «unsure» y `skipped` (Fase 1B) se descartan.
      for (const [id, v] of Object.entries(parsed.verdicts)) if (isVerdict(v)) verdicts[id] = v;
    }
    return { verdicts };
  } catch {
    return EMPTY_LEDGER;
  }
}

async function loadOnboarding(scope: StorageScope): Promise<boolean> {
  try {
    return (await AsyncStorage.getItem(scopedKey(scope, ONBOARDING_STORAGE_KEY))) === 'true';
  } catch {
    return false;
  }
}

function deriveActivity(ledger: Ledger): Activity {
  const values = Object.values(ledger.verdicts);
  return {
    evaluated: values.length,
    fit: values.filter((v) => v === 'fit').length,
    noFit: values.filter((v) => v === 'no_fit').length,
  };
}

export function SessionProvider({
  children,
  scope,
  accountReady = true,
}: {
  children: ReactNode;
  /** Ámbito local (cuenta o demo). `null`: sin sesión; no se carga ni se muestra nada. */
  scope: StorageScope | null;
  /**
   * La cuenta ya puede usar la app (sin requisitos pendientes). Mientras no lo esté, los roles del
   * servidor no se piden: la API respondería 403 y el error quedaría fijado al terminar el registro.
   */
  accountReady?: boolean;
}) {
  const repositories = useRepositories();
  // Id del ámbito para el que ya se leyó el almacenamiento (evita mostrar datos del anterior).
  const [loadedFor, setLoadedFor] = useState<string | null>(null);
  const [storedRoles, setRolesState] = useState<Role[]>([]);
  // Roles en el servidor (cuentas): id del ámbito para el que ya se leyeron y fallo de lectura.
  const [rolesLoadedFor, setRolesLoadedFor] = useState<string | null>(null);
  const [rolesFailedFor, setRolesFailedFor] = useState<string | null>(null);
  const [rolesNonce, setRolesNonce] = useState(0);
  const serverRoles = repositories.me.roles;
  const [storedLedger, setLedger] = useState<Ledger>(EMPTY_LEDGER);
  const [storedSeen, setOnboardingSeen] = useState(false);
  // Espejo síncrono para que llamadas seguidas no pierdan actualizaciones.
  const ledgerRef = useRef<Ledger>(EMPTY_LEDGER);
  // El ámbito se identifica por valor (no por referencia de objeto).
  const currentId = scope ? scopeId(scope) : null;
  const currentScope = useMemo<StorageScope | null>(
    () =>
      currentId === null
        ? null
        : currentId === 'demo'
          ? { kind: 'demo' }
          : { kind: 'account', accountId: currentId },
    [currentId],
  );
  // Sin ámbito, o mientras se lee el nuevo, no se muestra ni se escribe nada del anterior.
  const rolesReady = !serverRoles || rolesLoadedFor === currentId;
  const ready = currentId !== null && loadedFor === currentId && rolesReady;
  const rolesError = !!serverRoles && currentId !== null && rolesFailedFor === currentId;

  useEffect(() => {
    // Cambio de ámbito: lo del anterior queda oculto (`ready` es false hasta leer lo nuevo).
    ledgerRef.current = EMPTY_LEDGER;
    if (!currentScope) return;
    let active = true;
    // Cuentas: los roles son del servidor (fuente de verdad), no del almacenamiento local.
    void Promise.all([
      serverRoles ? Promise.resolve<Role[]>([]) : loadRoles(currentScope),
      loadLedger(currentScope),
      loadOnboarding(currentScope),
    ]).then(([loadedRoles, loadedLedger, seen]) => {
      if (!active) return;
      ledgerRef.current = loadedLedger;
      if (!serverRoles) setRolesState(loadedRoles);
      setLedger(loadedLedger);
      setOnboardingSeen(seen);
      setLoadedFor(scopeId(currentScope));
    });
    return () => {
      active = false;
      // El ámbito deja de estar cargado (evita escribir sobre datos que se van a releer).
      setLoadedFor(null);
    };
  }, [currentScope, serverRoles]);

  // Roles del servidor: se leen al entrar en la cuenta; una respuesta tardía de otro ámbito se ignora.
  useEffect(() => {
    if (!currentScope || !serverRoles || !accountReady) return;
    let active = true;
    const id = scopeId(currentScope);
    serverRoles
      .get()
      .then((flags) => {
        if (!active) return;
        setRolesState(rolesFromFlagsLocal(flags));
        setRolesFailedFor(null);
        setRolesLoadedFor(id);
      })
      .catch(() => {
        if (active) setRolesFailedFor(id);
      });
    return () => {
      active = false;
      setRolesLoadedFor(null);
    };
  }, [currentScope, serverRoles, rolesNonce, accountReady]);

  const reloadRoles = useCallback(() => {
    setRolesFailedFor(null);
    setRolesNonce((n) => n + 1);
  }, []);

  const persist = useCallback(
    async (key: string, value: string): Promise<void> => {
      if (!currentScope || !ready) return;
      await AsyncStorage.setItem(scopedKey(currentScope, key), value);
    },
    [currentScope, ready],
  );

  const commitLedger = useCallback(
    (next: Ledger) => {
      ledgerRef.current = next;
      setLedger(next);
      persist(ACTIVITY_STORAGE_KEY, JSON.stringify(next)).catch(() => undefined);
    },
    [persist],
  );

  const applyRoles = useCallback(
    async (next: Role[]) => {
      if (!currentScope || !ready) return;
      if (serverRoles) {
        // El servidor decide: solo cambia lo que él confirma (y los errores llegan a quien llama).
        const saved = await serverRoles.set({
          cupid: next.includes('cupid'),
          seeking: next.includes('candidate'),
        });
        setRolesState(rolesFromFlagsLocal(saved));
        return;
      }
      setRolesState(next);
      await persist(ROLES_STORAGE_KEY, JSON.stringify(next));
    },
    [currentScope, ready, persist, serverRoles],
  );

  const setMode = useCallback(
    (choice: ModeChoice) => applyRoles(rolesFromChoice(choice)),
    [applyRoles],
  );

  const setRoles = useCallback(
    async (next: Role[]) => {
      const valid = next.filter(isRole);
      const choice = choiceFromRoles(valid);
      if (!choice) return;
      await applyRoles(rolesFromChoice(choice));
    },
    [applyRoles],
  );

  const recordVerdict = useCallback(
    (pairId: string, verdict: EvaluationVerdict) => {
      if (!currentScope || !ready) return;
      const current = ledgerRef.current;
      if (current.verdicts[pairId] === verdict) return;
      commitLedger({ ...current, verdicts: { ...current.verdicts, [pairId]: verdict } });
    },
    [commitLedger, currentScope, ready],
  );

  const markOnboardingSeen = useCallback(async () => {
    if (!currentScope || !ready) return;
    setOnboardingSeen(true);
    await persist(ONBOARDING_STORAGE_KEY, 'true');
  }, [currentScope, ready, persist]);

  /** Borra los datos locales del ámbito actual (en demo: reinicia la demo). */
  const resetDemo = useCallback(async () => {
    setRolesState([]);
    ledgerRef.current = EMPTY_LEDGER;
    setLedger(EMPTY_LEDGER);
    setOnboardingSeen(false);
    await Promise.all([
      currentScope ? clearScope(currentScope) : undefined,
      repositories.demo?.reset(),
    ]);
  }, [repositories, currentScope]);

  const roles = useMemo(() => (ready ? storedRoles : []), [ready, storedRoles]);
  const ledger = ready ? storedLedger : EMPTY_LEDGER;
  const onboardingSeen = ready && storedSeen;
  const activity = useMemo(() => deriveActivity(ledger), [ledger]);

  const value = useMemo<SessionValue>(
    () => ({
      ready,
      rolesError,
      reloadRoles,
      roles,
      mode: choiceFromRoles(roles),
      activity,
      evaluationsThisSession: activity.evaluated,
      verdicts: ledger.verdicts,
      onboardingSeen,
      setMode,
      setRoles,
      recordVerdict,
      markOnboardingSeen,
      resetDemo,
    }),
    [
      ready,
      rolesError,
      reloadRoles,
      roles,
      activity,
      ledger.verdicts,
      onboardingSeen,
      setMode,
      setRoles,
      recordVerdict,
      markOnboardingSeen,
      resetDemo,
    ],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error('useSession must be used inside <SessionProvider>');
  return ctx;
}
