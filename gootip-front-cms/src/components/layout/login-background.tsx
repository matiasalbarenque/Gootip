export const LoginBackground = () => (
  <div
    aria-hidden="true"
    className="pointer-events-none absolute inset-0 overflow-hidden bg-surface"
  >
    <div className="absolute inset-0 bg-[radial-gradient(120%_90%_at_50%_0%,#fff_0%,#f5f5f4_45%,#e7e5e4_100%)] dark:hidden" />

    <div className="absolute -top-48 -left-28 size-136 rounded-full bg-[#a7f3d0]/40 blur-3xl dark:opacity-25 motion-safe:animate-login-drift" />
    <div className="absolute top-[30%] -right-48 size-152 rounded-full bg-[#bae6fd]/40 blur-3xl [--login-drift-duration:36s] dark:opacity-25 motion-safe:animate-login-drift" />
    <div className="absolute -bottom-60 left-1/4 size-136 rounded-full bg-[#fef3c7]/60 blur-3xl [--login-drift-duration:40s] dark:opacity-25 motion-safe:animate-login-drift" />
    <div className="absolute top-1/4 left-[calc(50%-14rem)] size-112 rounded-full bg-[#ffe4e6]/40 blur-3xl [--login-drift-duration:36s] dark:opacity-25 motion-safe:animate-login-drift" />

    <div className="absolute inset-0 bg-[linear-gradient(to_right,rgb(0_0_0/3.5%)_1px,transparent_1px),linear-gradient(to_bottom,rgb(0_0_0/3.5%)_1px,transparent_1px)] bg-size-[56px_56px] mask-[radial-gradient(70%_60%_at_50%_40%,#000_30%,transparent_100%)]" />
    <div className="absolute inset-0 bg-[radial-gradient(60%_55%_at_50%_50%,transparent_40%,rgb(0_0_0/6%)_100%)]" />
  </div>
);
