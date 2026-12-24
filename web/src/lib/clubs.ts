/** Letters and spaces only, so "Saint-Étienne", "St. Pauli" and "nott'm forest" match however they are typed. */
export const plain = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f'’.]/g, "").toLowerCase().replace(/[^a-z0-9ß-ÿ]+/g, " ").trim();

/** Clubs whose name, or another name people use for them ("psg", "man utd"), has a word starting with what was typed. Best match first. */
export function findClubs(clubs: string[], aliases: Record<string, string[]>, typed: string, max = 4): string[] {
  const q = plain(typed);
  if (q.length < 2) return [];
  const rank = (name: string) => (name === q ? 0 : name.startsWith(q) ? 1 : ` ${name}`.includes(` ${q}`) ? 2 : 9);
  const found = clubs.map((club) => ({ club, at: Math.min(rank(plain(club)), ...(aliases[club] ?? []).map((a) => rank(a) + 0.5)) }));
  return found.filter((f) => f.at < 9).sort((a, b) => a.at - b.at).slice(0, max).map((f) => f.club);
}
