"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  FileText,
  FolderGit2,
  History,
  LogOut,
  Settings,
  ShieldAlert,
} from "lucide-react";
import {
  apiFetch,
  getStoredOrgId,
  setStoredOrgId,
  setStoredToken,
} from "@/lib/api";
import type { OrganizationSettings, User } from "@/lib/types";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: Activity },
  { href: "/repositories", label: "Repositories", icon: FolderGit2 },
  { href: "/failures", label: "Recurring Incidents", icon: AlertTriangle },
  { href: "/history", label: "Run History", icon: History },
  { href: "/reports", label: "Incident Reports", icon: FileText },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [orgSettings, setOrgSettings] = useState<OrganizationSettings | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const me = await apiFetch<User>("/auth/me");
        if (!active) return;
        setUser(me);
        const currentOrgId = getStoredOrgId();
        if (!currentOrgId && me.organizations[0]) {
          setStoredOrgId(me.organizations[0].id);
        }
        const settings = await apiFetch<OrganizationSettings>("/organizations/current");
        if (active) setOrgSettings(settings);
      } catch {
        if (active) router.push("/login");
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [router]);

  async function handleLogout() {
    try {
      await apiFetch("/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    setStoredToken(null);
    router.push("/login");
  }

  function handleOrgChange(orgId: string) {
    setStoredOrgId(orgId);
    window.location.reload();
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-600">
        Loading DeployLens workspace...
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="flex w-64 shrink-0 flex-col border-r border-slate-200 bg-white">
        <div className="flex items-center gap-2.5 border-b border-slate-200 px-5 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-slate-900 text-white">
            <ShieldAlert className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-semibold text-slate-900">DeployLens</div>
            <div className="text-[11px] text-slate-500">Failure Intelligence</div>
          </div>
        </div>

        {user && user.organizations.length > 0 && (
          <div className="border-b border-slate-200 px-4 py-3">
            <label className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-slate-500">
              Organization
            </label>
            <select
              value={getStoredOrgId() || user.organizations[0].id}
              onChange={(e) => handleOrgChange(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 focus:border-slate-900 focus:outline-none"
            >
              {user.organizations.map((org) => (
                <option key={org.id} value={org.id}>
                  {org.name} ({org.role})
                </option>
              ))}
            </select>
          </div>
        )}

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-slate-900 text-white"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-200 p-4">
          <div className="mb-2 truncate text-xs font-medium text-slate-800">
            {user?.full_name}
          </div>
          <div className="mb-3 truncate text-[11px] text-slate-500">{user?.email}</div>
          <button
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-2 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {orgSettings?.mock_mode && (
          <div className="border-b border-amber-200 bg-amber-50 px-6 py-2 text-xs text-amber-900">
            <span className="font-semibold">Mock / Demo Mode Active:</span> GitHub App
            credentials are not configured. Displaying representative local sample workflows
            and logs. Configure GitHub App credentials in <code className="font-mono">.env</code>{" "}
            for live repository webhooks.
          </div>
        )}
        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
