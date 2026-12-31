// Provides credential entry and optional fictional account shortcuts.
import { useId, useRef, useState } from "react";
import type { FormEvent, JSX } from "react";
import { useSession } from "./session";
import { config } from "../../shared/config";
import { ar } from "../../shared/i18n/ar";
import { Brand } from "../../shared/ui/Brand";
import { Button } from "../../shared/ui/Button";
import { Icon } from "../../shared/ui/Icon";
import { StateMessage } from "../../shared/ui/StateMessage";

const demoSignIns = [
  ["owner@copper.demo", ar.auth.demoOwner],
  ["reviewer@copper.demo", ar.auth.demoReviewer],
  ["limited@copper.demo", ar.auth.demoLimited],
  ["owner@nile.demo", ar.auth.demoOther],
] as const;

export function LoginPage(): JSX.Element {
  const session = useSession();
  const id = useId();
  const emailInput = useRef<HTMLInputElement>(null);
  const passwordInput = useRef<HTMLInputElement>(null);
  const [isVisible, setVisible] = useState(false);
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<unknown>();

  async function submit(email: string, password: string): Promise<void> {
    if (pending) return;
    setPending(email);
    setError(undefined);
    try {
      await session.signIn(email, password);
    } catch (failure) {
      setError(failure);
    } finally {
      setPending(null);
    }
  }

  function submitForm(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void submit(String(data.get("email") ?? ""), String(data.get("password") ?? ""));
  }

  function fillDemo(): void {
    if (!config.localDemo || !emailInput.current || !passwordInput.current) return;
    emailInput.current.value = config.localDemo.email;
    passwordInput.current.value = config.localDemo.password;
    setVisible(false);
    setError(undefined);
  }

  return (
    <main className="login-layout">
      <section className="login-content">
        <div className="login-inner">
          <Brand />
          <header className="login-heading">
            <h1>{ar.auth.title}</h1>
            <p>{ar.auth.description}</p>
          </header>
          <form onSubmit={submitForm} className="login-form">
            <label htmlFor={id + "-email"}>{ar.auth.email}</label>
            <div className="login-field">
              <Icon name="mail" size={17} />
              <input
                ref={emailInput}
                id={id + "-email"}
                name="email"
                type="email"
                dir="ltr"
                autoComplete="username"
                placeholder="name@company.com"
                maxLength={254}
                required
              />
            </div>
            <label htmlFor={id + "-password"}>{ar.auth.password}</label>
            <div className="login-field">
              <Icon name="lock" size={17} />
              <input
                ref={passwordInput}
                id={id + "-password"}
                name="password"
                dir="ltr"
                type={isVisible ? "text" : "password"}
                autoComplete="current-password"
                maxLength={128}
                required
              />
              <Button
                variant="ghost"
                className="icon-button"
                onClick={() => setVisible(!isVisible)}
                aria-label={isVisible ? ar.auth.hide : ar.auth.show}
              >
                <Icon name={isVisible ? "eyeOff" : "eye"} size={17} />
              </Button>
            </div>
            {error !== undefined && <StateMessage kind="error" error={error} />}
            {config.localDemo && (
              <Button onClick={fillDemo} disabled={pending !== null}>
                {ar.auth.fillDemo}
              </Button>
            )}
            <Button type="submit" variant="primary" disabled={pending !== null}>
              {pending && !demoSignIns.some(([email]) => email === pending)
                ? ar.auth.signingIn
                : ar.auth.signIn}
              <Icon name="arrow" size={17} />
            </Button>
            {import.meta.env.MODE === "demo" && (
              <Button
                disabled={pending !== null}
                onClick={() => {
                  if (!emailInput.current || !passwordInput.current) return;
                  emailInput.current.value = "zeadtest@gmail.com";
                  passwordInput.current.value = "12345";
                  setVisible(false);
                  emailInput.current.form?.requestSubmit();
                }}
              >
                zead
              </Button>
            )}
          </form>
          {config.isDemo && (
            <section className="demo-login">
              <h2>{ar.auth.demoTitle}</h2>
              <p>{ar.auth.demoHelp}</p>
              <div className="demo-accounts">
                {demoSignIns.map(([email, label], index) => (
                  <Button
                    key={email}
                    className={index === 0 ? "demo-owner" : ""}
                    disabled={pending !== null}
                    onClick={() => void submit(email, "")}
                  >
                    {pending === email ? ar.auth.signingIn : label}
                    {index === 0 && <Icon name="arrow" size={16} />}
                  </Button>
                ))}
              </div>
            </section>
          )}
        </div>
      </section>
      <aside className="login-panel">
        <div className="login-grid" aria-hidden="true" />
        <div className="login-art" aria-hidden="true">
          <div className="paper paper--back">
            <Icon name="file" size={42} />
          </div>
          <div className="paper paper--front">
            <Icon name="layers" size={33} />
            <i />
            <i />
            <i />
            <span>
              <Icon name="checkCircle" size={34} />
            </span>
          </div>
        </div>
        <div className="login-panel-copy">
          <h2>{ar.auth.panel}</h2>
          <p>{ar.auth.panelCopy}</p>
          <span>
            <Icon name="shield" size={18} />
            {ar.auth.secure}
          </span>
        </div>
      </aside>
    </main>
  );
}
