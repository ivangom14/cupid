import { createContext, useContext } from 'react';

/** true dentro del navegador de pestañas: la barra inferior ya ocupa la zona segura inferior. */
export const InTabsContext = createContext(false);

export function useInTabs(): boolean {
  return useContext(InTabsContext);
}
