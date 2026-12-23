/** The repository on GitHub: the site starts its workflows and links to its files. */
export const REPOSITORY = "ChoiInYeol/verdict-archive"
export const REPO_URL = `https://github.com/${REPOSITORY}`

export const workflowUrl = (workflow: string) => `${REPO_URL}/actions/workflows/${workflow}`
