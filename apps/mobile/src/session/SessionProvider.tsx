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
import {
  choiceFromRoles,
  isRole,
  rolesFromChoice,
  type EvaluationVerdict,
  type ModeChoice,
  type Role,
} from '@/domain';

export const ROLES_STORAGE_KEY = 'cupii.roles.v1';
export const ACTIVITY_STORAGE_KEY = 'cupii.activity.v1';
export const ONBOARDING_STORAGE_KEY = 'cupii.onboarding.v1';

/** Actividad local derivada del registro por par (nunca se puede duplicar). */
export interface Activity {
  evaluated: number;
  fit: number;
  unsure: number;
  noFit: number;
  skipped: number;
}

interface Ledger {
  verdicts: Record<string, EvaluationVerdict>;
  skipped: number;
}

const EMPTY_LEDGER: Ledger = { verdicts: {}, skipped: 0 };

interface SessionValue {
  /** false hasta que se han leído todas las claves persistidas. */
  ready: boolean;
  roles: Role[];
  mode: ModeChoice | null;
  activity: Activity;
  /** = activity.evaluated (compatibilidad). */
  evaluationsThisSession: number;
  onboardingSeen: boolean;
  setMode: (choice: ModeChoice) => Promise<void>;
  /** Roles independientes; se ignora una lista vacía o inválida. */
  setRoles: (roles: Role[]) => Promise<void>;
  recordVerdict: (pairId: string, verdict: EvaluationVerdict) => void;
  retractVerdict: (pairId: string) => void;
  recordSkip: () => void;
  retractSkip: () => void;
  markOnboardingSeen: () => Promise<void>;
  resetDemo: () => Promise<void>;
}

const SessionContext = createContext<SessionValue | null>(null);

const isVerdict = (v: unknown): v is EvaluationVerdict =>
  v === 'fit' || v === 'unsure' || v === 'no_fit';

async function loadRoles(): Promise<Role[]> {
  try {
    const raw = await AsyncStorage.getItem(ROLES_STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    const roles = parsed.filter(isRole);
    return choiceFromRoles(roles) ? roles : [];
  } catch {
    return [];
  }
}

async function loadLedger(): Promise<Ledger> {
  try {
    const raw = await AsyncStorage.getItem(ACTIVITY_STORAGE_KEY);
    if (!raw) return EMPTY_LEDGER;
    const parsed = JSON.parse(raw) as { verdicts?: unknown; skipped?: unknown } | null;
    const verdicts: Record<string, EvaluationVerdict> = {};
    if (parsed && typeof parsed.verdicts === 'object' && parsed.verdicts !== null) {
      for (const [id, v] of Object.entries(parsed.verdicts)) if (isVerdict(v)) verdicts[id] = v;
    }
    const skipped =
      typeof parsed?.skipped === 'number' && Number.isInteger(parsed.skipped) && parsed.skipped > 0
        ? parsed.skipped
        : 0;
    return { verdicts, skipped };
  } catch {
    return EMPTY_LEDGER;
  }
}

async function loadOnboarding(): Promise<boolean> {
  try {
    return (await AsyncStorage.getItem(ONBOARDING_STORAGE_KEY)) === 'true';
  } catch {
    return false;
  }
}

function deriveActivity(ledger: Ledger): Activity {
  const values = Object.values(ledger.verdicts);
  return {
    evaluated: values.length,
    fit: values.filter((v) => v === 'fit').length,
    unsure: values.filter((v) => v === 'unsure').length,
    noFit: values.filter((v) => v === 'no_fit').length,
    skipped: ledger.skipped,
  };
}

const persist = (key: string, value: string) => {
  AsyncStorage.setItem(key, value).catch(() => undefined);
};

export function SessionProvider({ children }: { children: ReactNode }) {
  const repositories = useRepositories();
  const [ready, setReady] = useState(false);
  const [roles, setRolesState] = useState<Role[]>([]);
  const [ledger, setLedger] = useState<Ledger>(EMPTY_LEDGER);
  const [onboardingSeen, setOnboardingSeen] = useState(false);
  // Espejo síncrono para que llamadas seguidas no pierdan actualizaciones.
  const ledgerRef = useRef<Ledger>(EMPTY_LEDGER);

  useEffect(() => {
    let active = true;
    void Promise.all([loadRoles(), loadLedger(), loadOnboarding()]).then(
      ([storedRoles, storedLedger, seen]) => {
        if (!active) return;
        ledgerRef.current = storedLedger;
        setRolesState(storedRoles);
        setLedger(storedLedger);
        setOnboardingSeen(seen);
        setReady(true);
      },
    );
    return () => {
      active = false;
    };
  }, []);

  const commitLedger = useCallback((next: Ledger) => {
    ledgerRef.current = next;
    setLedger(next);
    persist(ACTIVITY_STORAGE_KEY, JSON.stringify(next));
  }, []);

  const applyRoles = useCallback(async (next: Role[]) => {
    setRolesState(next);
    await AsyncStorage.setItem(ROLES_STORAGE_KEY, JSON.stringify(next));
  }, []);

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
      const current = ledgerRef.current;
      if (current.verdicts[pairId] === verdict) return;
      commitLedger({ ...current, verdicts: { ...current.verdicts, [pairId]: verdict } });
    },
    [commitLedger],
  );

  const retractVerdict = useCallback(
    (pairId: string) => {
      const current = ledgerRef.current;
      if (!(pairId in current.verdicts)) return;
      const { [pairId]: _removed, ...rest } = current.verdicts;
      commitLedger({ ...current, verdicts: rest });
    },
    [commitLedger],
  );

  const recordSkip = useCallback(() => {
    const current = ledgerRef.current;
    commitLedger({ ...current, skipped: current.skipped + 1 });
  }, [commitLedger]);

  const retractSkip = useCallback(() => {
    const current = ledgerRef.current;
    if (current.skipped <= 0) return;
    commitLedger({ ...current, skipped: current.skipped - 1 });
  }, [commitLedger]);

  const markOnboardingSeen = useCallback(async () => {
    setOnboardingSeen(true);
    await AsyncStorage.setItem(ONBOARDING_STORAGE_KEY, 'true');
  }, []);

  const resetDemo = useCallback(async () => {
    setRolesState([]);
    ledgerRef.current = EMPTY_LEDGER;
    setLedger(EMPTY_LEDGER);
    setOnboardingSeen(false);
    await Promise.all([
      AsyncStorage.removeItem(ROLES_STORAGE_KEY),
      AsyncStorage.removeItem(ACTIVITY_STORAGE_KEY),
      AsyncStorage.removeItem(ONBOARDING_STORAGE_KEY),
      repositories.demo?.reset(),
    ]);
  }, [repositories]);

  const activity = useMemo(() => deriveActivity(ledger), [ledger]);

  const value = useMemo<SessionValue>(
    () => ({
      ready,
      roles,
      mode: choiceFromRoles(roles),
      activity,
      evaluationsThisSession: activity.evaluated,
      onboardingSeen,
      setMode,
      setRoles,
      recordVerdict,
      retractVerdict,
      recordSkip,
      retractSkip,
      markOnboardingSeen,
      resetDemo,
    }),
    [
      ready,
      roles,
      activity,
      onboardingSeen,
      setMode,
      setRoles,
      recordVerdict,
      retractVerdict,
      recordSkip,
      retractSkip,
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
