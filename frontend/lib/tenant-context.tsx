"use client"

import * as React from "react"
import { getTenants, type Tenant } from "@/lib/api"
import { createSupabaseBrowserClient } from "@/lib/supabase-browser"

type TenantContextValue = {
  activeTenant: Tenant | null
  setActiveTenant: (t: Tenant) => void
  tenants: Tenant[]
  setTenants: (t: Tenant[]) => void
  refreshTenants: () => Promise<void>
}

const TenantContext = React.createContext<TenantContextValue | null>(null)

export function useTenantContext(): TenantContextValue {
  const ctx = React.useContext(TenantContext)
  if (!ctx) throw new Error("useTenantContext must be used within TenantProvider")
  return ctx
}

export function TenantProvider({ children }: { children: React.ReactNode }) {
  const [tenants, setTenants] = React.useState<Tenant[]>([])
  const [activeTenant, setActiveTenantState] = React.useState<Tenant | null>(null)

  const setActiveTenant = React.useCallback((t: Tenant) => {
    setActiveTenantState(t)
  }, [])

  const refreshTenants = React.useCallback(async () => {
    const list = await getTenants()
    setTenants(list)

    setActiveTenantState((prev) => {
      if (prev && list.some((t) => t.id === prev.id)) return prev
      return list[0] ?? null
    })
  }, [])

  React.useEffect(() => {
    const supabase = createSupabaseBrowserClient()

    // Only fetch tenants when a valid Supabase session exists
    supabase.auth.getSession().then(({ data: { session } }) => {
      if (session) {
        refreshTenants().catch(() => {
          setTenants([])
          setActiveTenantState(null)
        })
      }
    })

    const { data: authListener } = supabase.auth.onAuthStateChange(
      (event: string) => {
        if (event === "SIGNED_OUT") {
          setTenants([])
          setActiveTenantState(null)
        } else if (event === "SIGNED_IN") {
          refreshTenants().catch(console.error)
        }
      }
    )

    return () => {
      authListener.subscription.unsubscribe()
    }
  }, [refreshTenants])

  const value = React.useMemo<TenantContextValue>(
    () => ({
      activeTenant,
      setActiveTenant,
      tenants,
      setTenants,
      refreshTenants,
    }),
    [activeTenant, setActiveTenant, tenants, refreshTenants]
  )

  return <TenantContext.Provider value={value}>{children}</TenantContext.Provider>
}
