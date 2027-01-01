"use client";
import { useState } from "react";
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

export function SignupForm({ needsCode }: { needsCode: boolean }) {
  const { busy, error, onSubmit } = useSubmit(async (f) => { await api("/api/auth/signup", "POST", { name: s(f, "name"), email: s(f, "email"), password: s(f, "password"), code: s(f, "code") || undefined }); return "/onboarding"; });
  return (
    <form onSubmit={onSubmit} className="space-y-4">
      {needsCode && <Field label="Access code" hint="We're letting families in a few at a time."><input className="field" name="code" autoComplete="off" required /></Field>}
      <Field label="Your name"><input className="field" name="name" autoComplete="name" required /></Field>
      <Field label="Email"><input className="field" name="email" type="email" autoComplete="email" required /></Field>
      <Field label="Password" hint="At least 10 characters."><input className="field" name="password" type="password" autoComplete="new-password" minLength={10} required /></Field>
      <Problem>{error}</Problem>
      <button className="btn-red w-full" disabled={busy}>{busy ? "Creating account" : "Create account"}</button>
    </form>
  );
}

export function JoinForm() {
  const { busy, error, onSubmit } = useSubmit(async (f) => { await api("/api/auth/join", "POST", { code: s(f, "code"), name: s(f, "name"), email: s(f, "email"), password: s(f, "password"), age13: f.get("age13") === "on" }); return "/feed"; });
  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <Field label="Invite code"><input className="field num uppercase" name="code" autoComplete="off" autoCapitalize="characters" placeholder="ABCDE-12345" required /></Field>
      <Field label="Your name"><input className="field" name="name" autoComplete="name" required /></Field>
      <Field label="Email"><input className="field" name="email" type="email" autoComplete="email" required /></Field>
      <Field label="Password" hint="At least 10 characters."><input className="field" name="password" type="password" autoComplete="new-password" minLength={10} required /></Field>
      <label className="flex min-h-11 items-center gap-3"><input type="checkbox" name="age13" required className="size-5 shrink-0 accent-red" /><span>I&apos;m 13 or older</span></label>
      <Problem>{error}</Problem>
      <button className="btn-red w-full" disabled={busy}>{busy ? "Joining" : "Join"}</button>
    </form>
  );
}

export function ForgotForm() {
  const [sent, setSent] = useState<string | null>(null), { busy, error, onSubmit } = useSubmit(async (f) => { await api("/api/auth/forgot", "POST", { email: s(f, "email") }); setSent(s(f, "email")); });
  if (sent) return <p role="status">If {sent} has an account, a link is on its way. It works for 1 hour. Check your spam folder too.</p>;
  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <Field label="Email"><input className="field" name="email" type="email" autoComplete="email" required /></Field>
      <Problem>{error}</Problem>
      <button className="btn-red w-full" disabled={busy}>{busy ? "Sending" : "Email me a link"}</button>
    </form>
  );
}

export function ResetForm({ token }: { token: string }) {
  const { busy, error, onSubmit } = useSubmit(async (f) => { await api("/api/auth/reset", "POST", { token, password: s(f, "password") }); return "/feed"; });
  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <Field label="New password" hint="At least 10 characters. This signs you out on every other device."><input className="field" name="password" type="password" autoComplete="new-password" minLength={10} required /></Field>
      <Problem>{error}</Problem>
      <button className="btn-red w-full" disabled={busy}>{busy ? "Saving" : "Save password"}</button>
    </form>
  );
}

export function VerifyForm({ token }: { token: string }) {
  const { busy, error, onSubmit } = useSubmit(async () => { await api("/api/auth/verify", "POST", { token }); return "/film/new"; });
  return <form onSubmit={onSubmit} className="space-y-4"><Problem>{error}</Problem><button className="btn-red w-full" disabled={busy}>{busy ? "Confirming" : "Confirm my email"}</button></form>;
}

export function ResendVerify() {
  const [sent, setSent] = useState(false), { busy, error, onSubmit } = useSubmit(async () => { await api("/api/auth/verify/send", "POST"); setSent(true); });
  return <form onSubmit={onSubmit} className="space-y-4"><Problem>{error}</Problem>{sent ? <p role="status">Sent. Check your inbox and spam folder.</p> : <button className="btn-line" disabled={busy}>{busy ? "Sending" : "Send the link again"}</button>}</form>;
}
