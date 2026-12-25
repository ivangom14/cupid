// Servidor falso en memoria de la Fase 12 sobre `fakeApi` (solo pruebas); cumple el contrato generado.
import type {
  DeviceView,
  NotificationPreferences,
  NotificationView,
} from '@/contracts/api.generated';
import { apiError, NOW, UNHANDLED, type FakeApi } from '@/test/fakeApi';

export const NID = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;

export function notification(n: number, over: Partial<NotificationView> = {}): NotificationView {
  return {
    id: NID(n),
    kind: 'match.new',
    category: 'matches',
    priority: 'high',
    icon: 'connection',
    title: `Aviso ${n}`,
    body: `Texto del aviso ${n}`,
    createdAt: NOW,
    updatedAt: NOW,
    readAt: null,
    expired: false,
    groupCount: 1,
    target: { kind: 'connection', ref: NID(900 + n) },
    targetAvailable: true,
    ...over,
  };
}

export function preferences(over: Partial<NotificationPreferences> = {}): NotificationPreferences {
  const category = (
    name: NotificationPreferences['categories'][number]['category'],
    inApp = true,
    configurable = true,
  ) => ({ category: name, inApp, inAppConfigurable: configurable, push: true });
  return {
    categories: [
      category('recommendations'),
      category('matches'),
      category('messages', false, false),
      category('account', true, false),
    ],
    pausedUntil: null,
    policyVersion: 'ntf-1',
    pushMode: 'generic',
    quietHours: { enabled: false, start: '23:00', end: '08:00', timeZone: 'UTC' },
    version: 1,
    ...over,
  };
}

export function device(over: Partial<DeviceView> = {}): DeviceView {
  return {
    id: NID(500),
    createdAt: NOW,
    current: true,
    label: null,
    lastSeenAt: NOW,
    permission: 'granted',
    platform: 'ios',
    pushEnabled: true,
    status: 'active',
    ...over,
  };
}

export interface FakeNotifications {
  items: NotificationView[];
  pageSize: number;
  prefs: NotificationPreferences;
  pushAvailable: boolean;
  devices: DeviceView[];
  unreadCapped: boolean;
}

export function installFakeNotifications(
  api: FakeApi,
  init: Partial<FakeNotifications> = {},
): FakeNotifications {
  const state: FakeNotifications = {
    items: [],
    pageSize: 3,
    prefs: preferences(),
    pushAvailable: true,
    devices: [],
    unreadCapped: false,
    ...init,
  };
  const unread = () => state.items.filter((n) => n.readAt === null).length;
  const previous = api.extra;
  api.extra = (method, path, body) => {
    const route = `${method} ${path}`;
    const url = new URL(`http://x${path}`);
    if (route === 'GET /me/notifications/unread-count') {
      return { unreadCount: unread(), unreadCapped: state.unreadCapped };
    }
    if (method === 'GET' && url.pathname === '/me/notifications') {
      const from = Number(url.searchParams.get('cursor') ?? 0);
      const end = from + state.pageSize;
      return {
        items: state.items.slice(from, end).map((n) => ({ ...n })),
        nextCursor: end < state.items.length ? String(end) : null,
        unreadCount: unread(),
        unreadCapped: state.unreadCapped,
      };
    }
    if (route === 'PUT /me/notifications/read-all') {
      const { upTo } = (body ?? {}) as { upTo?: string };
      let updated = 0;
      state.items = state.items.map((n) => {
        if (n.readAt !== null || (upTo && Date.parse(n.createdAt) > Date.parse(upTo))) return n;
        updated += 1;
        return { ...n, readAt: NOW };
      });
      return { updated, unreadCount: unread(), unreadCapped: false };
    }
    const read = /^\/me\/notifications\/([^/]+)\/read$/.exec(path)?.[1];
    if (method === 'PUT' && read) {
      const found = state.items.find((n) => n.id === read);
      if (!found) throw apiError(404, 'notification_not_found');
      found.readAt = NOW;
      return { ...found };
    }
    if (route === 'GET /me/notification-preferences') return state.prefs;
    if (route === 'PUT /me/notification-preferences') {
      const input = body as {
        expectedVersion: number;
        pushMode?: NotificationPreferences['pushMode'];
        quietHours?: NotificationPreferences['quietHours'];
        categories?: { category: string; push?: boolean; inApp?: boolean }[];
      };
      if (input.expectedVersion !== state.prefs.version) throw apiError(409, 'version_conflict');
      state.prefs = {
        ...state.prefs,
        version: state.prefs.version + 1,
        pushMode: input.pushMode ?? state.prefs.pushMode,
        quietHours: input.quietHours ?? state.prefs.quietHours,
        categories: state.prefs.categories.map((c) => {
          const change = input.categories?.find((x) => x.category === c.category);
          return change ? { ...c, push: change.push ?? c.push, inApp: change.inApp ?? c.inApp } : c;
        }),
      };
      return state.prefs;
    }
    if (route === 'PUT /me/notification-preferences/pause') {
      const { hours } = body as { hours: number };
      state.prefs = {
        ...state.prefs,
        pausedUntil: hours ? new Date(Date.now() + hours * 3_600_000).toISOString() : null,
      };
      return state.prefs;
    }
    if (route === 'GET /me/devices') {
      return { items: state.devices, pushAvailable: state.pushAvailable };
    }
    if (route === 'PUT /me/devices') {
      const created = device({ permission: (body as DeviceView).permission });
      state.devices = [created];
      return created;
    }
    const id = /^\/me\/devices\/([^/]+)$/.exec(path)?.[1];
    if (id && method === 'PATCH') return device({ id });
    if (id && method === 'DELETE') {
      state.devices = state.devices.filter((d) => d.id !== id);
      return undefined;
    }
    return previous ? previous(method, path, body) : UNHANDLED;
  };
  return state;
}
