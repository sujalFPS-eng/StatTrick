import { useNavigate } from "react-router-dom";
import { enc } from "../../lib/api";
import PlayerSearch from "../PlayerSearch";

/** The shortest way from "nice video" to a chart of your own: pick a name, get their pizza. */
export default function TryPlayer({ title = "Try it with your player", children = "Pick anyone in the top five leagues and see their strengths in one chart." }: { title?: string; children?: string }) {
  const nav = useNavigate();
  return (
    <section className="try-player">
      <div><h2>{title}</h2><p>{children}</p></div>
      <PlayerSearch placeholder="Type a player's name" label={title} onPick={(p) => nav(`/studio?player=${enc(p)}&chart=pizza&shared=1`)} />
    </section>
  );
}
