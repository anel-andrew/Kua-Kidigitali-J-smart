"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { toast } from "sonner";
import { Eye, EyeOff } from "@/components/icons";
import { homeFor, useAuth } from "@/lib/auth";
import { safeNext } from "@/lib/safe-next";
import { tr } from "@/lib/i18n";
import { errorText, fieldErrors } from "@/lib/sw";
import { Photo } from "@/components/photo";
import { FieldError } from "@/components/states";
import { clearOnInput, email as email_, focusFirstInvalid, minLength, problems, required } from "@/lib/validate";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

function Form({ mode }: { mode: "login" | "register" }) {
  const { login, register } = useAuth();
  const router = useRouter();
  const next = useSearchParams().get("next");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fields, setFields] = useState<Record<string, string>>({});
  const isRegister = mode === "register";
  const nextQuery = next ? `?next=${encodeURIComponent(next)}` : "";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setFields({});
    const found = problems({
      ...(isRegister ? { name: [required(name)] } : {}),
      email: [required(email), email_(email)],
      password: [required(password), isRegister ? minLength(password, 8) : undefined],
    });
    if (Object.keys(found).length > 0) {
      setFields(found);
      focusFirstInvalid(e.currentTarget);
      return;
    }
    if (isRegister && password.length < 8) {
      setFields({
        password: tr("Nenosiri liwe na herufi 8 au zaidi.", "Your password must be at least 8 characters."),
      });
      return;
    }
    setBusy(true);
    try {
      const user = isRegister ? await register(name.trim(), email.trim(), password) : await login(email.trim(), password);
      // Only follow same-site paths, never a full URL from the query string.
      const target = safeNext(next);
      // New learners choose their interests first (product definition, section 2), then carry on.
      toast.success(
        isRegister
          ? tr("Akaunti yako imefunguliwa.", "Your account has been created.")
          : tr(`Karibu tena, ${user.name.split(" ")[0]}.`, `Welcome back, ${user.name.split(" ")[0]}.`),
      );
      if (isRegister) router.replace(`/karibu${target ? `?next=${encodeURIComponent(target)}` : ""}`);
      else router.replace(target ?? homeFor(user));
    } catch (err) {
      setError(errorText(err));
      setFields(fieldErrors(err));
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto grid min-h-[calc(100vh-4rem)] max-w-6xl items-center gap-12 px-4 py-10 sm:px-6 lg:grid-cols-2">
      <div className="mx-auto w-full max-w-md">
        <h1 className="text-4xl font-extrabold text-usiku">
          {isRegister ? tr("Fungua akaunti yako", "Create your account") : tr("Karibu tena", "Welcome back")}
        </h1>
        <p className="mt-2 text-muted-foreground">
          {isRegister
            ? tr(
                "Ni bure. Utaanza kujifunza mara tu ukimaliza.",
                "It's free. You can start learning as soon as you finish.",
              )
            : tr("Ingia ili uendelee na masomo yako.", "Log in to continue your lessons.")}
        </p>
        <form onSubmit={submit} onInput={clearOnInput(setFields)} className="mt-8 space-y-5" noValidate>
          {error && (
            <p role="alert" className="rounded-xl border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">
              {error}
            </p>
          )}
          {isRegister && (
            <div>
              <Label htmlFor="name">{tr("Jina lako kamili", "Your full name")}</Label>
              <Input
                id="name" data-field="name" aria-invalid={!!fields.name} aria-describedby="name-error"
                className="mt-1.5 h-11"
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoComplete="name" 
              />
              <FieldError id="name-error" message={fields.name} />
            </div>
          )}
          <div>
            <Label htmlFor="email">{tr("Barua pepe", "Email")}</Label>
            <Input
              id="email" data-field="email" aria-invalid={!!fields.email} aria-describedby="email-error"
              type="email"
              className="mt-1.5 h-11"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="email" 
            />
            <FieldError id="email-error" message={fields.email} />
          </div>
          <div>
            <Label htmlFor="password">{tr("Nenosiri", "Password")}</Label>
            <div className="relative mt-1.5">
              <Input
                id="password" data-field="password" aria-invalid={!!fields.password} aria-describedby="password-error"
                type={show ? "text" : "password"}
                className="h-11 pr-11"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete={isRegister ? "new-password" : "current-password"} 
              />
              <button
                type="button"
                onClick={() => setShow((s) => !s)}
                aria-label={show ? tr("Ficha nenosiri", "Hide password") : tr("Onyesha nenosiri", "Show password")}
                className="absolute top-1/2 right-1 -translate-y-1/2 p-2.5 text-muted-foreground hover:text-foreground"
              >
                {show ? <EyeOff className="size-4.5" /> : <Eye className="size-4.5" />}
              </button>
            </div>
            {isRegister && !fields.password && (
              <p className="mt-1 text-sm text-muted-foreground">{tr("Herufi 8 au zaidi.", "At least 8 characters.")}</p>
            )}
            <FieldError id="password-error" message={fields.password} />
          </div>
          <Button
            type="submit"
            className="h-12 w-full rounded-xl text-base"
            loading={busy}
            disabled={busy}
          >
            {busy
              ? tr("Subiri...", "Please wait...")
              : isRegister
                ? tr("Fungua akaunti", "Create account")
                : tr("Ingia", "Log in")}
          </Button>
        </form>
        <p className="mt-6 text-sm text-muted-foreground">
          {isRegister
            ? tr("Tayari una akaunti? ", "Already have an account? ")
            : tr("Huna akaunti bado? ", "Don't have an account yet? ")}
          <Link
            href={(isRegister ? "/ingia" : "/jisajili") + nextQuery}
            className="font-semibold text-primary hover:underline"
          >
            {isRegister ? tr("Ingia", "Log in") : tr("Jisajili bure", "Sign up for free")}
          </Link>
        </p>
      </div>
      <div className="hidden aspect-[5/4] overflow-hidden rounded-3xl lg:block">
        <Photo src={isRegister ? "/images/register.jpg" : "/images/login.jpg"} alt="" />
      </div>
    </div>
  );
}

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  return (
    <Suspense>
      <Form mode={mode} />
    </Suspense>
  );
}
