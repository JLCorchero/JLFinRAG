const fixtures = import.meta.glob("../fixtures/*.json", {
  eager: true,
  query: "?raw",
  import: "default",
}) as Record<string, string>

export function readFixture<T>(name: string): T {
  const key = `../fixtures/${name}`
  const content = fixtures[key]
  if (content === undefined) throw new Error(`No existe la fixture ${name}`)
  return JSON.parse(content) as T
}
