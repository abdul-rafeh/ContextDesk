const baseUrl = process.env.BASE_URL || "http://127.0.0.1:8000";
const requests = Number(process.env.REQUESTS || "50");

async function main() {
  const started = Date.now();
  let ok = 0;
  for (let index = 0; index < requests; index += 1) {
    const response = await fetch(`${baseUrl}/api/v1/health/live`);
    if (response.ok) ok += 1;
  }
  const durationMs = Date.now() - started;
  console.log(JSON.stringify({ baseUrl, requests, ok, durationMs }));
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
