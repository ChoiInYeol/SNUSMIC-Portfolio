/** The best first, then the worst first, then the order the page began with. `sort` is a column's key, with a minus in front for the worst first. */
export const following = (sort: string, key: string) => (sort === key ? `-${key}` : sort === `-${key}` ? null : key)
