import type {Branch} from '../branches/model';

export type BranchOption = {id: string; label: string};

export const branchOptions = (branches: Branch[]): BranchOption[] => branches.map((branch) => ({id: branch.id, label: branch.values.name}));
