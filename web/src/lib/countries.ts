/* The countries of the leaderboard: ISO codes, with the four home nations in place of GB. api/board.py has the same list. */
const CODES = "AD AE AF AG AI AL AM AO AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ENG ER ES ET FI FJ FK FM FO FR GA GD GE GF GG GH GI GL GM GN GP GQ GR GT GU GW GY HK HN HR HT HU ID IE IL IM IN IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NIR NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SCO SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG US UY UZ VA VC VE VG VI VN VU WAL WF WS XK YE YT ZA ZM ZW";
const HOME: Record<string, string> = { ENG: "England", SCO: "Scotland", WAL: "Wales", NIR: "Northern Ireland" };
const names = new Intl.DisplayNames(["en"], { type: "region" });

export const countryName = (code: string) => HOME[code] ?? names.of(code) ?? code;
/** [code, name], by name. */
export const COUNTRIES: [string, string][] = CODES.split(" ").map((c): [string, string] => [c, countryName(c)]).sort((a, b) => a[1].localeCompare(b[1], "en"));
