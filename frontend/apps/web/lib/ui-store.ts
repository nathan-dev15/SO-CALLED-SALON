import {create} from 'zustand';
type UI={sidebarOpen:boolean;setSidebarOpen:(open:boolean)=>void};
export const useUIStore=create<UI>(set=>({sidebarOpen:false,setSidebarOpen:sidebarOpen=>set({sidebarOpen})}));
