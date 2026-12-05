/* Routes of the account screens, shared by the shell and the auth page. */
export const authPaths = {
  login: '/sign-in',
  register: '/sign-up',
  recovery: '/recover-account',
  verify: '/verify-email',
  reset: '/reset-password',
  link: '/link-google',
} as const;
