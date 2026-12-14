// Run by `devstack signin` inside a worktree's packages/server, through the server's own
// CLI loader, so the token comes from that checkout's sign-in code and lands in the
// database its mise env points at. Prints {"token","tokenId"} as one line of JSON.
import { db } from '@/db/knex'
import { createTestAppToken } from '@/modules/auth/tests/helpers/tokens'

const [email, name] = process.argv.slice(2)
const WEB_APP = 'spklwebapp'
const THIRTY_DAYS_MS = 30 * 24 * 3600 * 1000

const main = async () => {
  const user = await db('users').whereRaw('lower(email) = lower(?)', [email]).first()
  if (!user) throw new Error(`no user ${email} in this stack's database`)
  const scopes = (await db('server_apps_scopes').where({ appId: WEB_APP })).map(
    (r: { scopeName: string }) => r.scopeName
  )
  const token = await createTestAppToken({
    userId: user.id,
    name,
    scopes,
    lifespan: THIRTY_DAYS_MS,
    appId: WEB_APP
  })
  process.stdout.write(JSON.stringify({ token, tokenId: token.slice(0, 10) }) + '\n')
}

main()
  .catch((err: unknown) => {
    process.stderr.write(`${err instanceof Error ? err.message : String(err)}\n`)
    process.exitCode = 1
  })
  .finally(() => db.destroy())
