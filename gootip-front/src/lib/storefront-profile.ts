export const STOREFRONT_PROFILE_NAME_KEY = 'gootip_profile_name';
export const STOREFRONT_PROFILE_NAME_EVENT = 'gootip:profile-name-updated';

export const readStorefrontProfileName = () => {
  try {
    return window.localStorage.getItem(STOREFRONT_PROFILE_NAME_KEY) ?? '';
  } catch {
    return '';
  }
};

export const writeStorefrontProfileName = (name: string | null) => {
  try {
    if (name) window.localStorage.setItem(STOREFRONT_PROFILE_NAME_KEY, name);
    else window.localStorage.removeItem(STOREFRONT_PROFILE_NAME_KEY);
  } catch {
    // Profile display is optional when browser storage is unavailable.
  }
  window.dispatchEvent(new Event(STOREFRONT_PROFILE_NAME_EVENT));
};

export const clearStorefrontProfileName = () => writeStorefrontProfileName(null);
