// The medical ID saved on this phone, so SOS and the ID card work with no internet.
// Saved only when the user chooses to, and removed when they sign out.
const KEY = "unimed.card";

export function cardFromMe(me) {
  const p = me.profile || {};
  return {
    name: `${me.first_name} ${me.last_name}`.trim(), date_of_birth: p.date_of_birth, age: p.age, sex: p.sex,
    blood_group: p.blood_group, genotype: p.genotype, allergies: p.allergies, chronic_conditions: p.chronic_conditions,
    current_medications: p.current_medications, contact_name: p.emergency_contact_name, contact_phone: p.emergency_contact_phone,
    saved_at: new Date().toISOString(),
  };
}

export function loadCard() {
  try { return JSON.parse(localStorage.getItem(KEY) || "null"); } catch { return null; }
}

export function saveCard(card) {
  try { localStorage.setItem(KEY, JSON.stringify(card)); return true; } catch { return false; }
}

export function clearCard() {
  try { localStorage.removeItem(KEY); } catch { /* storage unavailable */ }
}

// WhatsApp needs the international format: 0803 123 4567 becomes 2348031234567.
export function intlPhone(phone) {
  let digits = String(phone || "").replace(/[^\d+]/g, "");
  if (digits.startsWith("+")) return digits.slice(1);
  if (digits.startsWith("0") && digits.length === 11) return `234${digits.slice(1)}`;
  return digits;
}
