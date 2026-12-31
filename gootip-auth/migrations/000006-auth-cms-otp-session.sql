-- Only a session created by successful email OTP verification receives this proof.
alter table "auth"."session" add column "emailOtpVerified" boolean not null default false;

-- OAuth resource policy claims take precedence over provider claim hooks.
alter table "auth"."oauthResource" add constraint "oauthResource_auth_claims_check"
  check (not ("customClaims" ?| array['role', 'gootip_email_otp']));
