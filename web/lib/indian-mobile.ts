export function normalizeIndianMobile(raw: string): string | null {
  let digits = raw.replace(/[\s.()[\]-]/g, "").replace(/^\+/, "").replace(/^0/, "");
  if (digits.length === 12 && digits.startsWith("91")) digits = digits.slice(2);
  return /^[6-9][0-9]{9}$/.test(digits) ? `+91${digits}` : null;
}

export function displayIndianMobile(number: string): string {
  return `+91 ${number.slice(3, 8)} ${number.slice(8)}`;
}
