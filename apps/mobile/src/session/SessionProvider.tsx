import AsyncStorage from '@react-native-async-storage/async-storage';
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import { choiceFromRoles, isRole, rolesFromChoice, type ModeChoice, type Role } from '@/domain';

export const ROLES_STORAGE_KEY = 'cupii.roles.v1';

interface SessionValue {
  /** false until persisted roles have been read. */
  ready: boolean;
  roles: Role[];
  mode: ModeChoice | null;
  evaluationsThisSession: number;
  setMode: (choice: ModeChoice) => Promise<void>;
  recordEvaluation: () => void;
  resetDemo: () => Promise<void>;
}

const SessionContext = createContext<SessionValue | null>(null);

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

export function SessionProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [roles, setRoles] = useState<Role[]>([]);
  const [evaluationsThisSession, setEvaluations] = useState(0);

  useEffect(() => {
    let active = true;
    void loadRoles().then((stored) => {
      if (!active) return;
      setRoles(stored);
      setReady(true);
    });
    return () => {
      active = false;
    };
  }, []);

  const setMode = useCallback(async (choice: ModeChoice) => {
    const next = rolesFromChoice(choice);
    setRoles(next);
    await AsyncStorage.setItem(ROLES_STORAGE_KEY, JSON.stringify(next));
  }, []);

  const resetDemo = useCallback(async () => {
    setRoles([]);
    setEvaluations(0);
    await AsyncStorage.removeItem(ROLES_STORAGE_KEY);
  }, []);

  const recordEvaluation = useCallback(() => setEvaluations((n) => n + 1), []);

  const value = useMemo<SessionValue>(
    () => ({
      ready,
      roles,
      mode: choiceFromRoles(roles),
      evaluationsThisSession,
      setMode,
      recordEvaluation,
      resetDemo,
    }),
    [ready, roles, evaluationsThisSession, setMode, recordEvaluation, resetDemo],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error('useSession must be used inside <SessionProvider>');
  return ctx;
}
