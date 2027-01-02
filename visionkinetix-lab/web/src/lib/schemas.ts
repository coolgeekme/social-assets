import { z } from "zod";
import { COLORS, SPORTS } from "./sports";

export const CONSENT_VERSION = "2027-01-01";
const opt = (s: z.ZodString) => s.trim().optional().transform((v) => v || null);
const color = z.enum(COLORS).nullish().transform((v) => v ?? null);
const password = z.string().min(10, "Use at least 10 characters for the password.").max(200);
const email = z.string().trim().toLowerCase().pipe(z.email("Enter a valid email."));
const name = z.string().trim().min(1, "Enter a name.").max(60);

export const Signup = z.object({ name, email, password, code: z.string().max(100).optional() });
export const Forgot = z.object({ email });
export const Reset = z.object({ token: z.string().min(20, "That link is incomplete. Open it from the email again.").max(200), password });
export const Verify = z.object({ token: z.string().min(20, "That link is incomplete. Open it from the email again.").max(200) });
export const Login = z.object({ email, password: z.string().min(1, "Enter your password.") });
export const Join = z.object({ code: z.string().trim().min(8, "Enter the invite code."), name, email, password, age13: z.literal(true, "You need to be 13 or older to have your own login. Your parent can still show you everything.") });

export const Athlete = z.object({
  name, sport: z.enum(Object.keys(SPORTS) as [string, ...string[]]), position: z.string().min(1, "Pick a position.").max(40), level: z.string().min(1, "Pick a level.").max(40),
  jersey_number: z.string().trim().regex(/^\d{0,2}$/, "Jersey number is 0 to 99.").nullish().transform((v) => v || null),
  shoe_color: color, sleeve: z.enum(["left", "right", "both"]).nullish().transform((v) => v ?? null),
  wristband: z.enum(["left", "right", "both"]).nullish().transform((v) => v ?? null), other_cue: opt(z.string().max(120)),
});
export const NewAthlete = Athlete.extend({ consent: z.literal(true, "A parent or guardian has to agree before we can take film.") });

export const NewFilm = z.object({
  title: z.string().trim().min(1, "Name this film, like \"vs Central\".").max(80),
  played_on: z.iso.date().nullish().transform((v) => v ?? null),
  segment: z.enum(["full", "first_half", "second_half", "clip"]).default("full"),
  source: z.enum(["upload", "link", "inbox"]), url: z.string().max(2000).optional(), inbox_file: z.string().max(300).optional(),
  team_color: z.enum(COLORS, "Pick the color your team wore."), opponent_color: color,
  rights: z.literal(true, "Confirm you're allowed to use this film."),
});
export const BeginUpload = z.object({ name: z.string().min(1).max(300), size: z.number().int().positive().max(60e9, "Films can be up to 60 GB."), fingerprint: z.string().min(8).max(200), start_s: z.number().min(0).max(86400).default(0) });
export const Confirm = z.object({ yes: z.array(z.number().int()).max(50), none: z.boolean().default(false) });
export const FeedEvent = z.object({ key: z.string().regex(/^(yt:[\w-]{11}|drill:[\w-]{1,60})$/), action: z.enum(["view", "save", "unsave", "done", "hide"]) });
export const Goal = z.object({ drill_id: z.string().max(60), per_week: z.number().int().min(1).max(7), goal: z.number().min(0).max(10000) });
export const DrillLog = z.object({ drill_id: z.string().max(60), value: z.number().min(0).max(10000) });
