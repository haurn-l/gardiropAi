import { api, userId } from '../../../shared/api/server';

type Profile = { username: string; stylePreferences: string | null };
const path = `/api/v1/users/${userId}`;
function toPreferences(profile: Profile) {
  const values = profile.stylePreferences ? JSON.parse(profile.stylePreferences) : [];
  const styles = Array.isArray(values) ? values : values?.styles;
  return {
    name: profile.username,
    styles: Array.isArray(styles) ? styles.filter((x): x is string => typeof x === 'string') : [],
  };
}
export async function fetchProfile() {
  return toPreferences(await api<Profile>(path));
}
export async function saveStyles(styles: string[]) {
  const current = await api<Profile>(path);
  const previous = current.stylePreferences ? JSON.parse(current.stylePreferences) : {};
  const next = Array.isArray(previous) ? styles : { ...previous, styles };
  return toPreferences(
    await api<Profile>(`${path}/style`, {
      method: 'PUT',
      body: JSON.stringify(next),
    }),
  );
}
