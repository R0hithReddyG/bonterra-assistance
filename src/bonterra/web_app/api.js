/** A refusal from the server. `code` is one of the codes in the specification. */
export class Refusal extends Error {
  constructor({ code, message }) {
    super(message);
    this.code = code;
  }
}

async function send(path, body) {
  const options = body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const response = await fetch(path, options);
  const answer = await response.json();
  if (!response.ok) throw new Refusal(answer);
  return answer;
}

export const signIn = (staff_id, password) => send("/api/sign-in", { staff_id, password });
export const signOut = () => send("/api/sign-out", {});
export const me = () => send("/api/me");

export async function tool(name, args = {}) {
  const answer = await send(`/api/tools/${name}`, args);
  return answer.result ?? answer; // lists arrive wrapped as {result: [...]}
}
