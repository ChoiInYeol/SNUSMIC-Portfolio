/** How every table keeps its order in the address: a column's key for the order it is known for, a minus in front for the other way round. */
export type Order<K extends string> = { key: K; turned: boolean }

/** Anything that is not one of the columns is as good as not there. */
export function readOrder<K extends string>(text: string | null, keys: readonly K[], first: K): Order<K> {
  const turned = text?.startsWith("-") ?? false, key = (turned ? text!.slice(1) : text) as K
  return keys.includes(key) ? { key, turned } : { key: first, turned: false }
}
export const writeOrder = ({ key, turned }: Order<string>) => `${turned ? "-" : ""}${key}`

/** A press on a column's title: its own order first, then the other way round. */
export const pressed = <K extends string>(now: Order<K>, key: K): Order<K> => ({ key, turned: now.key === key && !now.turned })
