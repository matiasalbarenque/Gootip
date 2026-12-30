-- Better Auth two-factor plugin 1.7.20 and CMS email delivery state.
alter table "auth"."user" add column "twoFactorEnabled" boolean default false;

create table "auth"."twoFactor" (
  "id" text not null primary key,
  "secret" text not null,
  "backupCodes" text not null,
  "userId" text not null references "auth"."user" ("id") on delete cascade,
  "verified" boolean default true,
  "failedVerificationCount" integer default 0,
  "lockedUntil" timestamptz
);

create index "twoFactor_secret_idx" on "auth"."twoFactor" ("secret");
create index "twoFactor_userId_idx" on "auth"."twoFactor" ("userId");

create table "auth"."emailOtpDelivery" (
  "jobId" uuid not null primary key,
  "challengeId" text not null unique references "auth"."verification" ("id") on delete cascade,
  "recipient" text not null,
  "encryptedCode" text not null,
  "expiresAt" timestamptz not null,
  "publishAttemptId" uuid,
  "publishAttemptUntil" timestamptz,
  "state" text not null check ("state" in ('pending', 'published'))
);

create index "emailOtpDelivery_expiresAt_idx" on "auth"."emailOtpDelivery" ("expiresAt");

create table "auth"."emailOtpSend" (
  "id" uuid not null primary key,
  "userId" text not null references "auth"."user" ("id") on delete cascade,
  "createdAt" timestamptz not null default clock_timestamp()
);

create index "emailOtpSend_userId_createdAt_idx" on "auth"."emailOtpSend" ("userId", "createdAt");
create index "emailOtpSend_createdAt_idx" on "auth"."emailOtpSend" ("createdAt");
