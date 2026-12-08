const view = document.querySelector("#view");

async function get(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${response.status} ${path}`);
  return response.json();
}

function escapeHtml(value) {
  const element = document.createElement("span");
  element.textContent = String(value);
  return element.innerHTML;
}

function logo(team) {
  return team.abbreviation
    ? `<img src="/assets/nba/teams/${team.abbreviation.toLowerCase()}/primary.png" alt="">`
    : "";
}

async function loadWorld() {
  try {
    const world = await get("/api/world");
    document.querySelector("#world-status").textContent = world.status;
    document.querySelector("#world-clock").textContent = new Date(world.world_time).toLocaleString();
    const fixtures = await get("/api/fixtures?status=scheduled&limit=1");
    if (fixtures.length) {
      document.querySelector("#next-fixture").innerHTML =
        `${fixtures[0].away_team_id} @ ${fixtures[0].home_team_id}<br>` +
        `<span class="muted">${new Date(fixtures[0].tipoff_utc).toLocaleString()}</span>`;
    } else {
      document.querySelector("#next-fixture").textContent = "No scheduled fixture";
    }
  } catch (error) {
    document.querySelector("#world-status").textContent = "Disconnected";
  }
}

async function renderFixtures() {
  const fixtures = await get("/api/fixtures?limit=150");
  view.innerHTML = `<table><thead><tr><th>Tipoff</th><th>Away</th><th>Home</th><th>Status</th></tr></thead><tbody>` +
    fixtures.map(row => `<tr><td>${new Date(row.tipoff_utc).toLocaleString()}</td><td>${escapeHtml(row.away_team_id)}</td><td>${escapeHtml(row.home_team_id)}</td><td>${escapeHtml(row.status)}</td></tr>`).join("") +
    `</tbody></table>`;
}

async function renderMatches() {
  const matches = await get("/api/matches?limit=100");
  view.innerHTML = `<table><thead><tr><th>Match</th><th>Status</th><th>Score</th><th>Period</th></tr></thead><tbody>` +
    matches.map(row => `<tr><td>${escapeHtml(row.id)}</td><td>${escapeHtml(row.status)}</td><td class="score">${row.away_points}–${row.home_points}</td><td>${row.period}</td></tr>`).join("") +
    `</tbody></table>`;
}

async function renderStandings() {
  const standings = await get("/api/standings");
  view.innerHTML = `<table><thead><tr><th>Team</th><th>W</th><th>L</th><th>PF</th><th>PA</th></tr></thead><tbody>` +
    standings.map(row => `<tr><td>${escapeHtml(row.display_name)}</td><td>${row.wins}</td><td>${row.losses}</td><td>${row.points_for}</td><td>${row.points_against}</td></tr>`).join("") +
    `</tbody></table>`;
}

async function renderTeams() {
  const teams = await get("/api/teams");
  view.innerHTML = `<div class="grid">${teams.map(team =>
    `<article class="card"><div class="team">${logo(team)}<strong>${escapeHtml(team.display_name)}</strong></div><p class="muted">${escapeHtml(team.conference)} · ${escapeHtml(team.division)}</p></article>`
  ).join("")}</div>`;
}

async function renderPlayers() {
  const players = await get("/api/players?limit=500");
  view.innerHTML = `<div class="grid">${players.map(player =>
    `<article class="card"><strong>${escapeHtml(player.display_name)}</strong><p class="muted">${escapeHtml(player.position || "Position unavailable")}</p><p>Profile confidence ${player.confidence == null ? "N/A" : Math.round(player.confidence * 100) + "%"}</p></article>`
  ).join("")}</div>`;
}

const renders = { fixtures: renderFixtures, matches: renderMatches, standings: renderStandings, teams: renderTeams, players: renderPlayers };

document.querySelectorAll(".tabs button").forEach(button => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".tabs button").forEach(item => item.classList.remove("active"));
    button.classList.add("active");
    renders[button.dataset.view]();
  });
});

loadWorld();
renderFixtures();
setInterval(loadWorld, 1000);
