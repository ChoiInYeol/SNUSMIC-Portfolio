const HANGUL = 0xac00

/** A name with the particle its last sound asks for: 코스피가, S&P 500이. A number is read in Korean. */
export function josa(name: string, pair: "이/가" | "과/와" | "은/는" | "을/를"): string {
  const last = name.charCodeAt(name.length - 1) - HANGUL
  const closed = last >= 0 ? last % 28 > 0 : /[013678]$/.test(name)
  return name + pair.split("/")[closed ? 0 : 1]
}
