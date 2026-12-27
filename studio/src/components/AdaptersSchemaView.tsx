import { EXPORTED_SCHEMAS } from '../types'
import type { AdapterDescriptor, ProfilesConfig } from '../types'

interface AdaptersSchemaViewProps {
  profiles: ProfilesConfig
  activeProfile: string
  adapters: AdapterDescriptor[]
}

export function AdaptersSchemaView({
  profiles,
  activeProfile,
  adapters,
}: AdaptersSchemaViewProps) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      <section className="panel" aria-labelledby="profiles-heading">
        <h2 id="profiles-heading">Execution Profiles (profiles.yaml)</h2>
        <div className="adapter-table-wrap">
          <table className="adapter-table">
            <thead>
              <tr>
                <th scope="col">Profile</th>
                <th scope="col">Text</th>
                <th scope="col">Speech</th>
                <th scope="col">Alignment</th>
                <th scope="col">Image</th>
                <th scope="col">Renderer</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(profiles.profiles).map(([profileName, cfg]) => (
                <tr key={profileName}>
                  <td>
                    <span className="mono" style={{ fontWeight: 600 }}>
                      {profileName}
                    </span>
                    {profileName === activeProfile && (
                      <span className="badge badge-clean" style={{ marginInlineStart: '0.4rem' }}>
                        Active
                      </span>
                    )}
                    <div className="muted">{cfg.description}</div>
                  </td>
                  <td className="mono">{cfg.text.provider}</td>
                  <td className="mono">{cfg.speech.provider}</td>
                  <td className="mono">{cfg.alignment.provider}</td>
                  <td className="mono">{cfg.image.provider}</td>
                  <td className="mono">{cfg.renderer.provider}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" aria-labelledby="adapters-heading">
        <h2 id="adapters-heading">Registered Providers &amp; Renderers</h2>
        <div className="adapter-table-wrap">
          <table className="adapter-table">
            <thead>
              <tr>
                <th scope="col">Capability</th>
                <th scope="col">Adapter</th>
                <th scope="col">Description</th>
              </tr>
            </thead>
            <tbody>
              {adapters.map((adapter) => (
                <tr key={`${adapter.capability}:${adapter.name}`}>
                  <td>
                    <span className="badge badge-info">{adapter.capability}</span>
                  </td>
                  <td className="mono" style={{ fontWeight: 600 }}>
                    {adapter.name}
                  </td>
                  <td>{adapter.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" aria-labelledby="schemas-heading">
        <h2 id="schemas-heading">Exported JSON Schema Contracts</h2>
        <p className="muted">
          Generated from OpenFrame&apos;s Python Pydantic v2 models via{' '}
          <code>openframe schema --out-dir studio/src/schemas</code>.
        </p>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {Object.entries(EXPORTED_SCHEMAS).map(([name, schemaDoc]) => (
            <details key={name} className="schema-details">
              <summary>{name}.schema.json</summary>
              <pre
                className="schema-pre"
                role="region"
                aria-label={`${name} JSON schema`}
                tabIndex={0}
              >
                <code>{JSON.stringify(schemaDoc, null, 2)}</code>
              </pre>
            </details>
          ))}
        </div>
      </section>
    </div>
  )
}
