import { fetchJSON } from "@/lib/api";

const githubRequestOptions = {
  allowUnauthorized: true,
  suppressAuthRedirect: true,
} as const;

export type GitHubConnectionStatus = {
  configured: boolean;
  connected: boolean;
  login: string;
  connection_id: string;
};

export type GitHubRepository = {
  name: string;
  url: string;
  description: string | null;
  is_private: boolean;
};

export async function getGitHubConnectionStatus(): Promise<GitHubConnectionStatus> {
  return fetchJSON<GitHubConnectionStatus>("/api/git/github/status", { cache: "no-store" }, githubRequestOptions);
}

export async function getGitHubRepositories(): Promise<GitHubRepository[]> {
  const result = await fetchJSON<{ repositories: GitHubRepository[] }>("/api/git/github/repositories", { cache: "no-store" }, githubRequestOptions);
  return result.repositories;
}

export async function startGitHubOAuth(returnTo: string): Promise<string> {
  const result = await fetchJSON<{ authorization_url: string }>("/api/git/github/oauth/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ return_to: returnTo }),
  }, githubRequestOptions);
  return result.authorization_url;
}

export async function disconnectGitHub(): Promise<void> {
  await fetchJSON<{ connected: boolean }>("/api/git/github/connection", { method: "DELETE" }, githubRequestOptions);
}
