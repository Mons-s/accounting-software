import postgres from 'npm:postgres@3.4.4'

const corsHeaders = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'content-type',
}

Deno.serve(async (req: Request) => {
  if (req.method === 'OPTIONS') {
    return new Response('ok', { headers: corsHeaders })
  }

  if (req.method !== 'POST') {
    return new Response(JSON.stringify({ error: 'Method not allowed' }), { status: 405 })
  }

  let body: { activation_key?: string; machine_id?: string }
  try {
    body = await req.json()
  } catch {
    return new Response(JSON.stringify({ error: 'Invalid JSON' }), { status: 400 })
  }

  const { activation_key, machine_id } = body
  if (!activation_key || !machine_id) {
    return new Response(
      JSON.stringify({ error: 'activation_key and machine_id are required' }),
      { status: 400, headers: corsHeaders }
    )
  }

  const dbUrl = Deno.env.get('SUPABASE_DB_URL') ?? ''
  if (!dbUrl) {
    return new Response(JSON.stringify({ error: 'DB not configured' }), { status: 500 })
  }

  const sql = postgres(dbUrl, { max: 1, idle_timeout: 10 })

  try {
    // Look up the activation key
    const rows = await sql`
      SELECT id, shop_id, pg_url, client_name, plan, expiry_date, machine_id, activated_at
      FROM accounting.activation_keys
      WHERE key = ${activation_key}
    `

    if (rows.length === 0) {
      return new Response(
        JSON.stringify({ error: 'Invalid activation key. Contact support.' }),
        { status: 404, headers: corsHeaders }
      )
    }

    const row = rows[0]

    // Already activated — allow same machine to re-activate (re-install)
    if (row.activated_at && row.machine_id && row.machine_id !== machine_id) {
      return new Response(
        JSON.stringify({ error: 'This key is already registered to a different machine. Contact support to transfer.' }),
        { status: 409, headers: corsHeaders }
      )
    }

    const now = new Date().toISOString()

    if (!row.activated_at) {
      // First use: bind key to this machine
      await sql`
        UPDATE accounting.activation_keys
        SET machine_id = ${machine_id}, activated_at = ${now}
        WHERE key = ${activation_key}
      `

      // Ensure the shop row exists (FK parent for ledger_accounts and other per-shop tables)
      await sql`
        INSERT INTO accounting.shops (id, name, license_key, plan)
        VALUES (${row.shop_id}, ${row.client_name}, ${activation_key}, ${row.plan})
        ON CONFLICT (id) DO NOTHING
      `

      // Create the license row
      await sql`
        INSERT INTO accounting.licenses (shop_id, client_name, is_active, plan, expiry_date, machine_id, created_at, last_seen)
        VALUES (${row.shop_id}, ${row.client_name}, true, ${row.plan}, ${row.expiry_date ?? null}, ${machine_id}, ${now}, ${now})
        ON CONFLICT (shop_id) DO UPDATE SET
          is_active = true,
          machine_id = ${machine_id},
          last_seen = ${now}
      `
    } else {
      // Re-activation: ensure shop row exists (idempotent) and update last_seen
      await sql`
        INSERT INTO accounting.shops (id, name, license_key, plan)
        VALUES (${row.shop_id}, ${row.client_name}, ${activation_key}, ${row.plan})
        ON CONFLICT (id) DO NOTHING
      `

      await sql`
        UPDATE accounting.licenses SET last_seen = ${now} WHERE shop_id = ${row.shop_id}
      `
    }

    return new Response(
      JSON.stringify({
        shop_id: row.shop_id,
        pg_url: row.pg_url,
        client_name: row.client_name,
        plan: row.plan,
      }),
      { status: 200, headers: { ...corsHeaders, 'Content-Type': 'application/json' } }
    )

  } catch (err) {
    console.error('activate-license error:', err)
    return new Response(JSON.stringify({ error: 'Internal error' }), { status: 500 })
  } finally {
    await sql.end()
  }
})
