import { mkdir, writeFile } from "node:fs/promises";
import { getGithubUserContribution } from "@snk/github-user-contribution";
import { getBestRoute } from "@snk/solver/getBestRoute";
import { getPathToPose } from "@snk/solver/getPathToPose";
import { createSvg } from "@snk/svg-creator";
import { snake4 } from "@snk/types/__fixtures__/snake";
import { cellsToGrid } from "generate-snake-animation/cellsToGrid";
import { parseEntry } from "generate-snake-animation/outputsOptions";

const token = process.env.GH_TOKEN!;
const calendar = await getGithubUserContribution("xiaodaitaishuai1", { githubToken: token });
const counts = new Map(calendar.map(day => [day.date, day.count]));

// Search by author because the secondary profile's public calendar can be empty.
async function addCommits(dates: string[]): Promise<number> {
  const range = dates[0] + ".." + dates[dates.length - 1];
  const params = new URLSearchParams({
    q: "is:public author:sjianji author-date:" + range,
    per_page: "100", sort: "author-date", order: "asc",
  });
  let added = 0;
  for (let page = 1; ; page++) {
    params.set("page", String(page));
    const response = await fetch("https://api.github.com/search/commits?" + params, {
      headers: { Authorization: "Bearer " + token, "User-Agent": "profile-snake" },
    });
    if (!response.ok) throw new Error("Commit search failed: " + response.status);
    const result = await response.json();
    if (result.incomplete_results) throw new Error("Incomplete commit search for " + range);
    if (page === 1 && result.total_count > 1000) {
      if (dates.length === 1) {
        counts.set(dates[0], counts.get(dates[0])! + result.total_count);
        return result.total_count;
      }
      const middle = Math.floor(dates.length / 2);
      return await addCommits(dates.slice(0, middle)) + await addCommits(dates.slice(middle));
    }
    for (const item of result.items) {
      const date = new Date(item.commit.author.date).toISOString().slice(0, 10);
      if (counts.has(date)) {
        counts.set(date, counts.get(date)! + 1);
        added++;
      }
    }
    if (page * 100 >= result.total_count) return added;
  }
}
const added = await addCommits([...counts.keys()].sort());
console.log("sjianji public commits added:", added);

// Use four intensities based on the combined daily totals.
const peak = Math.max(1, ...counts.values());
const cells = calendar.map(day => {
  const count = counts.get(day.date)!;
  return { ...day, count, level: Math.ceil(4 * count / peak) };
});
const grid = cellsToGrid(cells);
const route = getBestRoute(grid, snake4)!;
route.push(...getPathToPose(route[route.length - 1], snake4)!);
console.log(cells.filter(day => day.count > 0).length, "active days");

await mkdir("dist", { recursive: true });
for (const output of [
  "dist/snake.svg?palette=github-light&color_snake=%237C3AED",
  "dist/snake-dark.svg?palette=github-dark&color_snake=%23C084FC",
]) {
  const { filename, drawOptions, animationOptions } = parseEntry(output)!;
  await writeFile(filename, createSvg(grid, cells, route, drawOptions, animationOptions));
}
