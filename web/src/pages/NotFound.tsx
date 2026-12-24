import { useNavigate } from "react-router-dom";
import { enc } from "../lib/api";
import PageHeader from "../components/PageHeader";
import PlayerSearch from "../components/PlayerSearch";
import { Tools } from "./Home";

export default function NotFound() {
  const nav = useNavigate();
  return (
    <>
      <PageHeader title="Page not found" motif="goal" finding="That one went wide: there is nothing at this address. Search for a player or a club, or pick a page below."
        actions={<PlayerSearch placeholder="Type a player or a club" label="Search players and clubs" onPick={(p) => nav(`/player/${enc(p)}`)} onClub={(c) => nav(`/team/${enc(c)}`)} />} />
      <Tools title="Where to next?" />
    </>
  );
}
