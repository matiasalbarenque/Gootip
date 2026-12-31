import { Button } from '@base-ui/react/button';
import { useState } from 'react';
import { useForm } from 'react-hook-form';

import type { LoginFormValues, LoginPageProps } from '@/typings/pages/login-page';
import { AuthCard } from '@/components/layout/auth-card';
import { ColorThemeToggle } from '@/components/layout/color-theme-toggle';
import { LoginBackground } from '@/components/layout/login-background';
import { RhfTextField } from '@/components/rhf/rhf-text-field';
import { Input } from '@/components/ui/input';
import { beginCmsOAuthSignIn, cancelCmsOtp, sendCmsOtp, verifyCmsOtp } from '@/lib/cms-oauth';

export const LoginPage = (props: LoginPageProps) => {
  const { notice } = props;
  const {
    control,
    handleSubmit,
    formState: { isSubmitting },
  } = useForm<LoginFormValues>({ defaultValues: { email: '', password: '' } });
  const [error, setError] = useState<string | null>(null);
  const [otpStep, setOtpStep] = useState(false);
  const [code, setCode] = useState('');
  const [destination, setDestination] = useState<string | null>(null);
  const [otpBusy, setOtpBusy] = useState(false);

  const sendCode = async () => {
    setOtpBusy(true);
    setError(null);
    try {
      setDestination(await sendCmsOtp());
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : 'Could not send the code. Please try again.',
      );
    } finally {
      setOtpBusy(false);
    }
  };

  const signIn = handleSubmit(async (credentials) => {
    setError(null);
    try {
      const callback = await beginCmsOAuthSignIn(credentials);
      if (callback) window.location.assign(callback);
      else {
        setOtpStep(true);
        await sendCode();
      }
    } catch (caughtError) {
      setError(
        caughtError instanceof Error ? caughtError.message : 'Could not sign in. Please try again.',
      );
    }
  });

  const verifyCode = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setOtpBusy(true);
    setError(null);
    try {
      window.location.assign(await verifyCmsOtp(code));
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : 'Could not verify the code. Please try again.',
      );
    } finally {
      setOtpBusy(false);
    }
  };

  const restart = () => {
    cancelCmsOtp();
    setOtpStep(false);
    setDestination(null);
    setCode('');
    setError(null);
  };

  return (
    <main className="flex min-h-screen items-center justify-center overflow-hidden p-4">
      <LoginBackground />
      <div className="absolute top-4 right-4 z-10">
        <ColorThemeToggle className="rounded-full" iconClassName="size-[22px]" />
      </div>
      <AuthCard
        title={otpStep ? 'Verify your email' : 'Welcome back'}
        description={
          otpStep ? 'Enter the six-digit code to continue' : 'Sign in to your account to continue'
        }
      >
        {otpStep ? (
          <form aria-busy={otpBusy} onSubmit={verifyCode}>
            <fieldset className="flex min-w-0 flex-col gap-3" disabled={otpBusy}>
              {destination && (
                <p className="text-sm text-muted-foreground" role="status">
                  Code accepted for sending to {destination}.
                </p>
              )}
              <label className="text-sm font-medium" htmlFor="otp-code">
                Verification code
              </label>
              <Input
                id="otp-code"
                autoComplete="one-time-code"
                inputMode="numeric"
                pattern="[0-9]{6}"
                maxLength={6}
                required
                value={code}
                onChange={(event) => setCode(event.target.value.replace(/\D/g, '').slice(0, 6))}
              />
              {error && (
                <p className="text-sm text-destructive-foreground" role="alert">
                  {error}
                </p>
              )}
              <Button
                className="mt-2.5 h-10 cursor-pointer rounded-[0.55rem] bg-foreground font-medium text-background hover:bg-foreground/90 disabled:opacity-64 sm:h-9 sm:text-sm"
                type="submit"
                disabled={code.length !== 6}
              >
                Verify
              </Button>
              <Button className="cursor-pointer text-sm underline" type="button" onClick={sendCode}>
                Resend code
              </Button>
              <Button className="cursor-pointer text-sm underline" type="button" onClick={restart}>
                Start again
              </Button>
            </fieldset>
          </form>
        ) : (
          <form aria-busy={isSubmitting} onSubmit={signIn}>
            <fieldset className="flex min-w-0 flex-col gap-3" disabled={isSubmitting}>
              {notice && (
                <p
                  className="my-1 text-center text-sm text-[#9a3412] dark:text-orange-300"
                  role="status"
                >
                  {notice}
                </p>
              )}
              <RhfTextField
                autoComplete="email"
                control={control}
                id="email"
                label="Email"
                name="email"
                placeholder="you@example.com"
                required
                type="email"
              />
              <RhfTextField
                autoComplete="current-password"
                control={control}
                id="password"
                label="Password"
                name="password"
                placeholder="Your password"
                required
                showPasswordToggle
                type="password"
              />
              {error && (
                <p className="mt-1 text-sm text-destructive-foreground" role="alert">
                  {error}
                </p>
              )}
              <Button
                className="mt-2.5 h-10 cursor-pointer rounded-[0.55rem] bg-foreground font-medium text-background hover:bg-foreground/90 disabled:cursor-wait disabled:opacity-64 sm:h-9 sm:text-sm"
                disabled={isSubmitting}
                type="submit"
              >
                {isSubmitting ? 'Continuing…' : 'Continue'}
              </Button>
            </fieldset>
          </form>
        )}
        <p className="mt-6 text-center text-[0.8rem] text-muted-foreground">
          Gootip content management
        </p>
      </AuthCard>
    </main>
  );
};
