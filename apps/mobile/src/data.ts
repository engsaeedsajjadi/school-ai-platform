import { must, type Schemas, type Session } from "@school/api-client";

import { useResource } from "./resource";
import { useSignedIn } from "./session";
import { kv } from "./storage";

export type { Schemas };

/** A screen's data, cached per person and organisation so two accounts never see each other's copy. */
export function useTenantData<T>(key: string, loader: (s: Session, tenantId: string) => Promise<T>, deps: unknown[] = []) {
  const { session, tenantId, user } = useSignedIn();
  return useResource(kv, tenantId ? `cache:${user.id}:${tenantId}:${key}` : null, () => loader(session, tenantId), [tenantId, ...deps]);
}

export const tenantPath = (tenantId: string) => ({ params: { path: { tenant_id: tenantId } } });

export const myAssignments = (s: Session, tenant: string) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-assignments", tenantPath(tenant)));
export const myExams = (s: Session, tenant: string) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-exams", tenantPath(tenant)));
export const myTimetable = (s: Session, tenant: string) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-timetable", tenantPath(tenant)));
export const myClasses = (s: Session, tenant: string) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-classes", tenantPath(tenant)));
export const myLive = (s: Session, tenant: string) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-live-sessions", tenantPath(tenant)));
export const myChildren = (s: Session, tenant: string) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-children", tenantPath(tenant)));
export const myLearning = (s: Session, tenant: string) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-learning", tenantPath(tenant)));
export const unreadCount = (s: Session, tenant: string) =>
  must(s.api.GET("/api/v1/tenants/{tenant_id}/notifications/unread-count", tenantPath(tenant)));
