"use client";
import { api } from "@/lib/client";
import { Field, Problem, useSubmit } from "./form";

const s = (f: FormData, k: string) => String(f.get(k) ?? "");

export function LoginForm() {
  const { busy, error, onSubmit } = useSubmit(async (f) => { await api("/api/auth/login", "POST", { email: s(f, "email"), password: s(f, "password") }); return "/feed"; });
  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <Field label="Email"><input className="field" name="email" type="email" autoComplete="email" required /></Field>
      <Field label="Password"><input className="field" name="password" type="password" autoComplete="current-password" required /></Field>
      <Problem>{error}</Problem>
      <button className="btn-red w-full" disabled={busy}>{busy ? "Signing in" : "Sign in"}</button>
    </form>
  );
}

export function SignupForm() {
  const { busy, error, onSubmit } = useSubmit(async (f) => { await api("/api/auth/signup", "POST", { name: s(f, "name"), email: s(f, "email"), password: s(f, "password") }); return "/onboarding"; });
  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <Field label="Your name"><input className="field" name="name" autoComplete="name" required /></Field>
      <Field label="Email"><input className="field" name="email" type="email" autoComplete="email" required /></Field>
      <Field label="Password" hint="At least 10 characters."><input className="field" name="password" type="password" autoComplete="new-password" minLength={10} required /></Field>
      <Problem>{error}</Problem>
      <button className="btn-red w-full" disabled={busy}>{busy ? "Creating account" : "Create account"}</button>
    </form>
  );
}

export function JoinForm() {
  const { busy, error, onSubmit } = useSubmit(async (f) => { await api("/api/auth/join", "POST", { code: s(f, "code"), name: s(f, "name"), email: s(f, "email"), password: s(f, "password") }); return "/feed"; });
  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <Field label="Invite code"><input className="field num uppercase" name="code" autoComplete="off" autoCapitalize="characters" placeholder="ABCDE-12345" required /></Field>
      <Field label="Your name"><input className="field" name="name" autoComplete="name" required /></Field>
      <Field label="Email"><input className="field" name="email" type="email" autoComplete="email" required /></Field>
      <Field label="Password" hint="At least 10 characters."><input className="field" name="password" type="password" autoComplete="new-password" minLength={10} required /></Field>
      <Problem>{error}</Problem>
      <button className="btn-red w-full" disabled={busy}>{busy ? "Joining" : "Join"}</button>
    </form>
  );
}
