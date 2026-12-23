declare module "*/_worker.js" {
  export const ENDPOINTS: { path: string; what: string }[];
  const worker: { fetch(request: Request, env: { ASSETS: { fetch(url: URL): Promise<Response> } }): Promise<Response> };
  export default worker;
}
