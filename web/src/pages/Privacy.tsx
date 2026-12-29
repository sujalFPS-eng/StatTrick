import { Link } from "react-router-dom";
import PageHeader from "../components/PageHeader";

/** Privacy and terms in plain words. Change it when what we keep changes (api/accounts.py, api/google.py, api/guard.py, api/counts.py, src/lib/count.ts). */
export default function Privacy() {
  return (
    <>
      <PageHeader title="Privacy and terms" tone="white" finding="You can use all of StatTrick without an account. We show no ads, don't track you around the web and never sell anything about you." />
      <section className="card prose">
        <h2>Without an account</h2>
        <p>Your game results, shortlist and recent players are kept in your own browser. Clearing your browser's data for this site removes them.</p>
        <p>A 1v1 against a friend runs on our server, so that both of you play on the same clock. We keep the name you type, your answers and the score for two weeks, then delete them. Anyone who has the link sees who sent it, and the two players see each other's answers.</p>
        <h2>What we count</h2>
        <p>We count how much StatTrick is used, so we know what to work on: how many visits there are and which site or app they come from, and how many charts are made, pictures saved and games finished. These are totals for a day. We don't use cookies for this: your browser only remembers, until you close the tab, that this visit was counted. The totals say nothing about who did what.</p>
        <p>Vercel, which runs the site, also counts page views for us: the page, the site you came from, roughly where you are (country and city), and your kind of browser and device. It tells visitors apart by a scrambled code that it throws away after a day, not by your name. We leave your questions, login codes and match links out of what it gets.</p>
        <h2>With an account</h2>
        <p>An account is for keeping your game scores and comparing them with friends. We keep your player name, your friend code, your results in the games, your 1v1 matches and their scores, who your friends are, and when you made the account. Your friends see your player name and your scores.</p>
        <p>The leaderboard on the Play page is public, and you are on it if you leave that box ticked when you make an account, or join later. Then everyone can see your player name, your points and the country you picked, if any. We never work out your country ourselves. You can leave at any time, which takes you off at once.</p>
        <p>While you're logged in, your browser holds a login code, and one cookie holds the same code so you stay logged in. Logging out removes both. We use the cookie for nothing else.</p>
        <p>If you use a password, we keep only a scrambled form of it. We don't ask for your email address or your real name.</p>
        <p>Once a day we make a copy of the accounts and scores, in case something breaks, and keep it for two weeks.</p>
        <h2>If you continue with Google</h2>
        <p>Google tells us who signed in and sends the public part of your Google profile. We keep one thing: a scrambled form of the number Google uses for you, so we know you when you come back. We don't keep your name, picture or email address, and we can't see or change anything in your Google account. You can remove StatTrick at any time in your <a href="https://myaccount.google.com/connections">Google account's connections</a>.</p>
        <h2>Who else is involved</h2>
        <p>The site runs on Vercel and Render, and the database is at Neon. Fonts come from Google. Like any website, these services see your internet address when your browser contacts them. Our server uses that address for a short time to stop abuse, and does not store it with your account.</p>
        <p>What you type in Chart Studio may be sent to Google's Gemini to understand the question. Don't type anything private there.</p>
        <h2>Deleting your account</h2>
        <p>On the <Link to="/play">Play page</Link>, open "Your code and account" and choose "Delete my account". Your name, country, results, matches and friends are deleted at once, from our daily copies too, and can't be brought back.</p>
        <h2>Terms</h2>
        <p>StatTrick is free and comes as it is. Our prices, scores and forecasts are estimates and can be wrong, so don't bet or spend money on them. Pick a player name that insults nobody, play your own games for the leaderboard, and don't try to break the site or the games for others. We may remove accounts that do, or take them off the leaderboard.</p>
        <h2>Questions</h2>
        <p>Write to us on <a href="https://www.instagram.com/stattrick.footy/">Instagram</a> or <a href="https://x.com/stattrickfooty">X</a>. Last changed on 29 December 2026.</p>
      </section>
    </>
  );
}
