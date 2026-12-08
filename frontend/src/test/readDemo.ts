const demoFiles = import.meta.glob("../demo/*.json", {
  eager: true,
  query: "?raw",
  import: "default",
}) as Record<string, string>

export function readDemo<T>(name: string): T {
  const content = demoFiles[`../demo/${name}`]
  if (content === undefined) throw new Error(`No existe el fichero de demo ${name}`)
  return JSON.parse(content) as T
}
