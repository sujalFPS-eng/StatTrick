/** Letters and spaces only, so "Saint-Étienne", "St. Pauli" and "nott'm forest" match however they are typed. */
export const plain = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f'’.]/g, "").toLowerCase().replace(/[^a-z0-9ß-ÿ]+/g, " ").trim();

/** What a club's full name has around the part people know: "Liverpool FC", "OGC Nice", "1. FSV Mainz 05", "Como 1907". */
const FORMS = new Set("fc cf afc ac acf as ss ssc us uc rc rcd ud cd ca sd sv sc vfl vfb tsg fsv ogc aj sco bc cfc hsc estac calcio club".split(" "));
const isForm = (w: string) => FORMS.has(w) || /^\d+$/.test(w);
const bare = (q: string) => {
  const w = q.split(" ");
  while (w.length > 1 && (isForm(w[w.length - 1]) || /^[fca]$/.test(w[w.length - 1]))) w.pop();      // one letter: "liverpool f" on its way to "fc"
  while (w.length > 1 && isForm(w[0])) w.shift();
  return w.join(" ");
};

/** Clubs whose name, or another name people use for them ("psg", "man utd"), has a word starting with what was typed. Best match first.
 *  Nothing found: again without FC and the like. Not before, because Paris FC isn't Paris. */
export function findClubs(clubs: string[], aliases: Record<string, string[]>, typed: string, max = 4): string[] {
  const q = plain(typed), search = (t: string) => {
    if (t.length < 2) return [];
    const rank = (name: string) => (name === t ? 0 : name.startsWith(t) ? 1 : ` ${name}`.includes(` ${t}`) ? 2 : 9);
    const found = clubs.map((club) => ({ club, at: Math.min(rank(plain(club)), ...(aliases[club] ?? []).map((a) => rank(a) + 0.5)) }));
    return found.filter((f) => f.at < 9).sort((a, b) => a.at - b.at).slice(0, max).map((f) => f.club);
  };
  const hits = search(q);
  return hits.length ? hits : search(bare(q));
}
