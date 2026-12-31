// Renders the company shell, responsive navigation, and protected page outlet.
import { useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import { useSession } from "../features/auth/session";
import { config } from "../shared/config";
import { ar } from "../shared/i18n/ar";
import { Brand } from "../shared/ui/Brand";
import { Button } from "../shared/ui/Button";
import { Drawer } from "../shared/ui/Drawer";
import { Icon } from "../shared/ui/Icon";

export function AppLayout(): JSX.Element | null {
  const session = useSession();
  const { pathname } = useLocation();
  const [menu, setMenu] = useState(false);
  const main = useRef<HTMLElement>(null);
  useEffect(() => {
    main.current?.focus({ preventScroll: true });
  }, [pathname]);
  if (session.status !== "ready") return null;
  const { user, tenant } = session.identity;
  const section = pathname.endsWith("/review")
    ? ar.review.title
    : pathname.startsWith("/documents")
      ? ar.documents.title
      : ar.chat.title;

  const navigation = (
    <>
      <div className="workspace-label">{ar.app.work}</div>
      <nav className="workspace-nav" aria-label={ar.app.nav}>
        {session.hasPermission("ask_data") && (
          <NavLink to="/chat" onClick={() => setMenu(false)}>
            <Icon name="chat" />
            {ar.chat.title}
          </NavLink>
        )}
        {session.hasPermission("view_documents") && (
          <NavLink to="/documents" onClick={() => setMenu(false)}>
            <Icon name="file" />
            {ar.documents.title}
          </NavLink>
        )}
      </nav>
    </>
  );

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        {ar.app.skip}
      </a>
      <aside className="app-sidebar">
        <Brand />
        <div className="company-card">
          <span className="company-icon">
            <Icon name="building" size={18} />
          </span>
          <div>
            <small>{ar.app.company}</small>
            <strong>{tenant.name}</strong>
          </div>
        </div>
        {navigation}
        <div className="sidebar-account">
          <span className="avatar">{user.display_name.trim().slice(0, 1)}</span>
          <div>
            <strong>{user.display_name}</strong>
            <small>{ar.roles[user.role]}</small>
          </div>
          <Button
            className="icon-button"
            variant="ghost"
            onClick={session.signOut}
            title={ar.app.logout}
            aria-label={ar.app.logout}
          >
            <Icon name="logout" size={17} />
          </Button>
        </div>
      </aside>
      <div className="app-main">
        <header className="app-topbar">
          <div className="breadcrumbs">
            <Button
              className="mobile-menu icon-button"
              variant="ghost"
              onClick={() => setMenu(true)}
              aria-label={ar.app.menu}
            >
              <Icon name="menu" />
            </Button>
            <span>{ar.app.work}</span>
            <Icon name="chevron" size={15} />
            <strong>{section}</strong>
          </div>
          {config.isDemo ? (
            <span className="demo-label">
              <i />
              {ar.app.demo}
            </span>
          ) : (
            <span className="top-company">
              <Icon name="building" size={16} />
              {tenant.name}
            </span>
          )}
        </header>
        <main className="app-content" id="main-content" tabIndex={-1} ref={main}>
          <Outlet />
        </main>
      </div>
      {menu && (
        <Drawer title={ar.app.work} onClose={() => setMenu(false)}>
          <div className="mobile-navigation">
            <strong>{tenant.name}</strong>
            {navigation}
            <Button onClick={session.signOut}>
              <Icon name="logout" />
              {ar.app.logout}
            </Button>
          </div>
        </Drawer>
      )}
    </div>
  );
}
