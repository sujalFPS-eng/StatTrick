import { TERMS } from "../lib/glossary";

/** A closed "What does this mean?" line: how to read a chart, and its words explained. Native details, so tap, mouse and keyboard all work. */
export default function Words({ title = "What do these words mean?", read, of = [] }: { title?: string; read?: string; of?: string[] }) {
  const known = [...new Set(of)].filter((k) => TERMS[k]);
  if (!known.length && !read) return null;
  return (
    <details className="words">
      <summary>{title}</summary>
      {read && <p>{read}</p>}
      {known.length > 0 && <WordList of={known} />}
    </details>
  );
}
export const WordList = ({ of }: { of: string[] }) => <dl>{of.map((k) => <div key={k}><dt>{TERMS[k][0]}</dt><dd>{TERMS[k][1]}</dd></div>)}</dl>;
