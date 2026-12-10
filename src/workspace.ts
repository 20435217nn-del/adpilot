import { createContext, useContext } from "react";
import type { Alert, Bootstrap, Dataset, Filters, Scope } from "./data";

export type Workspace = {
  boot: Bootstrap; dataset: Dataset; filters: Filters; scope: Scope; version: number;
  updateScope: (filters: Partial<Scope>) => void;
  changeDataset: (id: string) => Promise<void>;
  refresh: () => Promise<void>;
  notify: (message: string, danger?: boolean) => void;
  openDiagnosis: (alert: Alert, scope?: Scope) => void;
  openSaved: (id: string) => void;
};

export const WorkspaceContext = createContext<Workspace | null>(null);

export function useWorkspace() {
  const context = useContext(WorkspaceContext);
  if (!context) throw new Error("Workspace context unavailable");
  return context;
}
