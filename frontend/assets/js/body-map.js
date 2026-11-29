// Tap-where-it-hurts figure. Regions map to symptom codes in the knowledge base.
export const REGIONS = {
  head: { label: "Head and face", groups: [
    ["Head", ["headache", "severe_sudden_headache", "dizziness", "fainting", "head_injury", "confusion", "seizure", "aura"]],
    ["Face", ["face_droop", "slurred_speech", "facial_pain_pressure", "swelling_face_lips"]],
    ["Eyes", ["red_eyes", "eye_discharge", "itchy_eyes", "blurred_vision", "sensitivity_to_light", "jaundice"]],
    ["Nose and mouth", ["runny_nose", "sneezing", "sore_throat"]]] },
  neck: { label: "Neck and throat", groups: [["", ["sore_throat", "hoarse_voice", "stiff_neck", "neck_shoulder_tension", "swelling_face_lips"]]] },
  chest: { label: "Chest", groups: [
    ["Pain", ["chest_pain", "crushing_chest_pain", "palpitations"]],
    ["Breathing", ["shortness_of_breath", "severe_breathing_difficulty", "wheezing", "cough", "productive_cough", "coughing_blood"]]] },
  upper_belly: { label: "Upper belly", groups: [["", ["upper_abdominal_burning", "abdominal_pain", "severe_abdominal_pain", "nausea", "vomiting", "vomiting_blood", "bloating", "loss_of_appetite"]]] },
  lower_belly: { label: "Lower belly", groups: [["", ["lower_abdominal_pain", "abdominal_pain", "severe_abdominal_pain", "menstrual_cramps", "diarrhoea", "rice_water_stool", "bloody_stool", "constipation", "bloating"]]] },
  pelvis: { label: "Urine and private parts", groups: [["", ["painful_urination", "frequent_urination", "cloudy_urine", "blood_in_urine", "dark_urine", "vaginal_bleeding"]]] },
  arms: { label: "Arms and hands", groups: [["", ["limb_swelling_injury", "muscle_pain_after_strain", "heavy_bleeding", "burns", "bite_poison", "one_side_weakness"]]] },
  legs: { label: "Legs and feet", groups: [["", ["leg_swelling", "one_leg_swelling_pain", "limb_swelling_injury", "muscle_pain_after_strain", "heavy_bleeding", "burns", "bite_poison"]]] },
  back: { label: "Back", groups: [["", ["back_pain", "flank_pain", "neck_shoulder_tension", "muscle_pain_after_strain"]]] },
  skin: { label: "Skin", groups: [["", ["rash", "itchy_skin", "hives", "itchy_blister_rash", "ring_shaped_patch", "non_blanching_rash", "burns", "pale_skin", "jaundice", "unusual_bleeding"]]] },
  whole: { label: "All over", groups: [["", ["fever", "chills", "sweating", "fatigue", "body_aches", "loss_of_appetite", "dehydration_signs", "unable_to_keep_fluids", "fainting"]]] },
  mind: { label: "Mood and sleep", groups: [["", ["anxiety_worry", "low_mood", "trouble_sleeping", "thoughts_of_self_harm"]]] },
};

const SHAPES = [
  ["head", '<ellipse cx="100" cy="38" rx="24" ry="28"/>'],
  ["neck", '<rect x="88" y="64" width="24" height="18" rx="4"/>'],
  ["chest", '<path d="M62 86 Q100 76 138 86 L134 150 L66 150 Z"/>'],
  ["upper_belly", '<path d="M66 150 L134 150 L132 190 L68 190 Z"/>'],
  ["lower_belly", '<path d="M68 190 L132 190 L132 222 L68 222 Z"/>'],
  ["pelvis", '<path d="M68 222 L132 222 L124 248 L100 258 L76 248 Z"/>'],
  ["arms", '<path d="M60 87 L45 93 L30 200 L22 252 L37 256 L50 206 L64 132 Z"/><path d="M140 87 L155 93 L170 200 L178 252 L163 256 L150 206 L136 132 Z"/>'],
  ["legs", '<path d="M76 250 L99 259 L97 392 L77 392 Z"/><path d="M101 259 L124 250 L123 392 L103 392 Z"/>'],
];

const SVG = `<svg viewBox="0 0 200 400" role="group" aria-label="Body, front view">${SHAPES.map(([k, d]) =>
  `<g class="region" data-region="${k}" role="button" tabindex="0" aria-pressed="false" aria-label="${REGIONS[k].label}"><title>${REGIONS[k].label}</title>${d}</g>`).join("")}</svg>`;

// Mounts the figure plus the off-figure buttons into `node`; onPick(regionKey) fires on tap or Enter.
export function mountBodyMap(node, extras, onPick) {
  node.innerHTML = SVG; // trusted static markup
  const all = () => [...node.querySelectorAll("[data-region]"), ...extras.querySelectorAll("[data-region]")];
  const pick = (key) => {
    all().forEach((r) => r.setAttribute("aria-pressed", String(r.dataset.region === key)));
    onPick(key);
  };
  node.querySelectorAll("[data-region]").forEach((g) => {
    g.addEventListener("click", () => pick(g.dataset.region));
    g.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(g.dataset.region); }
    });
  });
  extras.querySelectorAll("[data-region]").forEach((b) => b.addEventListener("click", () => pick(b.dataset.region)));
  return { reset: () => all().forEach((r) => r.setAttribute("aria-pressed", "false")) };
}
