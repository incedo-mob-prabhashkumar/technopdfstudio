export const HOSTED_STUDIO_ORIGIN = 'https://technopdfstudio-preview.onrender.com';
export const HOSTED_API_BASE_URL = 'https://technopdfstudio-api.onrender.com';

export function isHostedStudio(): boolean {
  return typeof window !== 'undefined' && window.location.origin === HOSTED_STUDIO_ORIGIN;
}
