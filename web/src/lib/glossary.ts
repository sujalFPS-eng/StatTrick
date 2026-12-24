/**
 * Every stat and term in plain words: one or two sentences a first-time viewer can follow.
 * Columns use their own key, so tables and charts can look theirs up. The forecast columns live in format.ts.
 */
export const TERMS: Record<string, [name: string, text: string]> = {
  gls_per90: ["Goals", "Goals scored."],
  xg_per90: ["Expected goals (xG)", "How many goals the player's shots would normally bring. A tap-in counts for almost 1, a shot from far out for almost 0. It shows how good the chances were, not who finished them."],
  sh_per90: ["Shots", "Every attempt at goal, on target or not."],
  sot_per90: ["Shots on target", "Shots that would have gone in without a save."],
  ast_per90: ["Assists", "Passes that led straight to a goal."],
  xag_per90: ["Expected assists (xA)", "How many assists the player's passes would normally bring, going by the chances they set up. It gives credit even when the teammate misses."],
  prgp_per90: ["Forward passes", "Passes that move the ball well towards the other team's goal, often called progressive passes. Sideways and back passes don't count."],
  prgc_per90: ["Forward runs", "Times the player ran with the ball well towards the other team's goal, often called progressive carries."],
  tkl_per90: ["Tackles", "Times the player went in to take the ball off an opponent."],
  int_per90: ["Interceptions", "Times the player cut out a pass meant for an opponent."],
  blk_per90: ["Shots blocked", "Shots stopped by getting in the way."],
  clr_per90: ["Clearances", "Times the player kicked or headed the ball away from danger."],
  aer_won_per90: ["Headers won", "High balls won against an opponent, often called aerial duels won."],
  saves_per90: ["Saves", "Shots the keeper stopped. Keepers at weaker teams face more shots, so they often have more."],
  psxg_net_per90: ["Goals prevented", "Goals the keeper kept out compared with what a typical keeper would let in from the same shots. Above 0 is better than typical."],
  per90: ["Per full match", "The total turned into a rate for every 90 minutes on the pitch, so a substitute and a regular starter can be compared fairly."],
  rank100: ["Score out of 100", "How many out of 100 players in the same position this player beats. 94 means better than 94 of them, 50 is the middle."],
  actual_value_m: ["Market price", "What FotMob thinks the player would sell for. It is their estimate, not a fee anybody has paid."],
  predicted_value_m: ["Our estimate", "What players of the same age, position, league, minutes and performance usually cost. It doesn't know about fame, trophies or contracts."],
  pred_value_low_m: ["Fair range", "The prices we would call fair for this player. About 7 in 10 real prices fall inside a range like this. It is wide because prices also depend on things we don't see, such as fame."],
  edge_z: ["Bargain score", "How far the market price is from our estimate, compared with how unsure we are. Above 1 is cheaper than we'd call fair, 0 is about right, below −1 is dearer."],
  surplus_value_m: ["Gap in €", "Our estimate minus the market price. A plus means the player costs less than we'd expect."],
  surplus_pct: ["Gap in %", "The same gap as a share of the market price. +100% means our estimate is twice the price."],
  status_premium_m: ["Extra for club and fame", "What the club, international caps and contract length add to our estimate. It can also be below zero."],
  similarity: ["Style match", "How alike two players' stats look. 100% would be the same style. It doesn't say who is better."],
  fit: ["Club fit", "How well the club suits the player, going by past transfers. 80 means a better fit than 80 of 100 clubs. It looks at playing style, price level, league, past clubs and nationality. It is no promise that a move would work, and goalkeepers aren't covered."],
  min: ["Minutes", "League minutes in the last six seasons, this one included."],
  contract_years_left: ["Contract left", "Years left today, going by the contracts on record at the last price update. Deals signed since aren't in it."],
  race: ["Race Score", "Our own score out of 100 for the season so far. It adds up goals, chances, match ratings, minutes, club results, national team tournaments and discipline. It is not a vote."],
  chances: ["Chances worth", "The goals and assists a player's chances would normally bring (xG and xA added up). More than this is hot form, luck or great finishing."],
  target: ["Target", "The level this club's playing style needs. A team that keeps the ball needs more passing, one that sits back needs more defending."],
};
export const statName = (c: string) => TERMS[c]?.[0] ?? c.replace(/_/g, " ");
