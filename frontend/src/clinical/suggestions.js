import { matchingRules } from "./rules.js";

// Local reference cards. Never infer a diagnosis or generate an order.
const pain =
  "https://www.ada.org/resources/research/science/evidence-based-dental-research/living-guideline-program/adult-adolescent-pain-management-toothache";
const endo =
  "https://www.aae.org/specialty/wp-content/uploads/sites/2/2017/07/endodonticdiagnosisfall2013.pdf";
const imaging =
  "https://adanews.ada.org/ada-news/2026/january/new-ada-recommendations-confirm-dental-imaging-most-effectively-used-in-moderation";
const warfarin =
  "https://companion.sdcep.org.uk/management-of-dental-patients-taking-anticoagulants-or-antiplatelet-drugs/treatment-recommendations/warfarin-or-another-vitamin-k-antagonist/";
const mucosa =
  "https://sdcepdentalprescribing.nhs.scot/guidance/ulceration-inflammation/local-analgesics/";
const normal = (s) =>
  (s || "")
    .normalize("NFKC")
    .trim()
    .toLowerCase()
    .replace(/\s+/g, " ")
    .replace(/[.]$/, "");
const uncertain =
  /\b(no|not|without|denies|denied|negative|resolved|previous|prior|history of|ruled? out|absent|unlikely|free of|possible|suspected|if|avoid|unclear|unsure)\b|\?|pain[- ]free/i;
const positive = (value, re) => !uncertain.test(value) && re.test(value);
const toothPain =
  /\b(tooth\s*ache|dental pain|painful (tooth|teeth)|(?:teeth|tooth|molar|wisdom tooth)\s+(?:pain|ache|hurts?)|pain (?:in|around|from|at|on) (?:the )?(?:\w+ ){0,4}(?:tooth|teeth|molars?|premolars?|incisors?)|pulpitis|दांत में दर्द|daant (?:mein|me) dard)\b/i;
const postOp =
  /\b(post[- ]?extraction pain|pain (?:after|following) (?:a |an |tooth |dental )*extraction)\b/i;
export const indications = [
  { value: "auto", label: "Match the consultation" },
  { value: "tooth", label: "Acute toothache · temporary relief" },
  { value: "post", label: "Pain after extraction" },
  { value: "ulcer", label: "Painful oral ulcer" },
  { value: "caries", label: "Suspected proximal caries" },
  { value: "endo", label: "Pulpal or apical evaluation" },
  { value: "inr", label: "Warfarin · planned bleeding procedure" },
];

export function optionsFor({
  draft,
  catalog,
  note,
  dob,
  age,
  today,
  general = false,
  context = "auto",
  groq,
}) {
  const medicines = [],
    tests = [],
    warnings = [];
  const add = (list, item) => {
    const key = normal(item.name);
    if (!key) return;
    const prior = list.find(
      (row) =>
        normal(row.name) === key && (!item.id || !row.id || item.id === row.id),
    );
    if (!prior) list.push(item);
    else if (item.id && !prior.id) Object.assign(prior, item);
  };
  const med = (name, reason, source, url, id) =>
    add(medicines, { name, reason, source, url, id, kind: "Medicine" });
  const test = (name, kind, reason, source, url) =>
    add(tests, { name, kind, reason, source, url });
  if (groq && context === "auto") {
    for (const item of groq.medicines)
      med(
        item.name.toLowerCase() === "acetaminophen" ? "Paracetamol" : item.name,
        item.reason,
        "Groq",
      );
    for (const item of groq.laboratory)
      test(item.name, "Laboratory", item.reason, "Groq");
    for (const item of groq.imaging)
      test(item.name, "Imaging", item.reason, "Groq");
  }
  for (const { rule, medicine } of general
    ? []
    : matchingRules(draft.assessment, catalog)) {
    const reason = rule.phrase + " · " + rule.basis;
    if (medicine) med(medicine.name, reason, "Clinic rule", null, medicine.id);
    if (rule.test)
      test(rule.test, rule.category || "Investigation", reason, "Clinic rule");
  }
  for (const name of note?.medicines || [])
    med(name, "Verify against the original note.", "Dictated");
  for (const name of note?.tests || [])
    test(
      name,
      "Lab or investigation",
      "Verify against the original note.",
      "Dictated",
    );
  for (const name of note?.imaging || [])
    test(name, "Imaging", "Verify against the original note.", "Dictated");

  if (general) return { medicines, tests, warnings, reviewedByGroq: !!groq };
  if (groq && context === "auto")
    return { medicines, tests, warnings, reviewedByGroq: true };
  const statements = [draft.complaint, draft.assessment, draft.exam].filter(
    Boolean,
  );
  const narrative = statements.join(" ");
  const adult =
    (Number.isInteger(age) && age >= 18) ||
    Boolean(
      dob &&
      today &&
      Number(today.slice(0, 4)) -
        Number(dob.slice(0, 4)) -
        (today.slice(5) < dob.slice(5) ? 1 : 0) >=
        18,
    );
  const matches = (key, re) =>
    context === "auto"
      ? statements.some((s) => positive(s, re))
      : context === key;
  const post = matches("post", postOp);
  const ache = !post && matches("tooth", toothPain);
  const ulcer = matches(
    "ulcer",
    /\b(aphthous|mouth ulcer|oral ulcer|canker sore|painful ulcer)\w*\b/i,
  );
  const pulp = matches(
    "endo",
    /\b(pulpitis|pulpal|periapical|apical periodontitis|endodontic|pain (?:on|when) biting|cold sensitivity)\b/i,
  );
  const decay = matches(
    "caries",
    /\b(caries|cavity|cavities|dental decay|tooth decay)\b/i,
  );
  const inr =
    context === "inr" ||
    (context === "auto" &&
      positive(draft.current || "", /\bwarfarin\b/i) &&
      positive(
        draft.plan || "",
        /\b(extract(?:ion)?|oral surgery|periodontal surgery)\b/i,
      ));
  const risk = [
    note?.transcript,
    note?.fields?.allergies,
    note?.fields?.current,
    note?.fields?.history,
    draft.allergies,
    draft.current,
    draft.history,
    draft.plan,
    narrative,
    ...(draft.rx || []).map((x) => x.medicine.name),
  ].join(" ");
  const generalRisk =
    /\b(pregnan\w*|breast[- ]?feeding|liver|hepatic|renal|kidney|warfarin|anticoagulant\w*|cirrhosis|dialysis)\b/i;
  const nsaidRisk =
    /\b(ibuprofen|nsaid\w*|aspirin|asthma|naproxen|diclofenac|gi bleed\w*|gastric ulcer|peptic ulcer|stomach ulcer|heart failure|apixaban|rivaroxaban|dabigatran|clopidogrel)\b/i;
  if (
    !adult &&
    (ache || post || ulcer || pulp || decay || inr || context !== "auto")
  )
    warnings.push("Reference options require a verified adult date of birth.");
  if (adult) {
    if (ache || post || ulcer) {
      const reason = post
        ? "Acute pain after extraction."
        : "Short-term relief of toothache when definitive care is delayed.";
      if (generalRisk.test(risk))
        warnings.push(
          "A medical history or medicine term needs review. Standard pain options have been withheld.",
        );
      else if (ulcer) {
        if (!/benzydamine|nsaid|asthma|aspirin/i.test(risk))
          med(
            "Benzydamine",
            "For local relief of painful oral ulceration. Check suitability of a topical formulation.",
            "SDCEP",
            mucosa,
          );
        else
          warnings.push(
            "Review the history before choosing a topical analgesic.",
          );
      } else {
        if (!nsaidRisk.test(risk))
          med(
            "Ibuprofen",
            reason + " Review NSAID suitability and concurrent medicines.",
            "ADA",
            pain,
          );
        else
          warnings.push(
            "Review NSAID risks or existing use. Ibuprofen has been withheld.",
          );
        if (!/paracetamol|acetaminophen|apap/i.test(risk))
          med(
            "Paracetamol",
            reason + " Check combined products and total exposure.",
            "ADA",
            pain,
          );
        else
          warnings.push(
            "Check existing paracetamol exposure or allergy before prescribing.",
          );
      }
    }
    if (ache || pulp) {
      test(
        "Pulp sensibility · cold test",
        "Chairside",
        "If pulpal disease is suspected, compare with control teeth.",
        "AAE",
        endo,
      );
      test(
        "Percussion and palpation",
        "Chairside",
        "Assess periradicular tenderness and compare with adjacent teeth.",
        "AAE",
        endo,
      );
      test(
        "Intraoral periapical radiograph",
        "Imaging",
        "For a localised endodontic question after examination and review of existing images.",
        "AAE",
        endo,
      );
    }
    if (decay)
      test(
        "Bitewing radiograph",
        "Imaging",
        "For posterior proximal caries where examination is insufficient. Review recent images first.",
        "ADA",
        imaging,
      );
    if (inr)
      test(
        "INR",
        "Laboratory",
        "For a patient taking warfarin before a procedure likely to bleed. Verify whether a recent result is adequate.",
        "SDCEP",
        warfarin,
      );
  }
  return { medicines, tests, warnings };
}
