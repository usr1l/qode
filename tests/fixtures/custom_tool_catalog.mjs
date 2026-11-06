// Synthetic metadata for catalog-growth and registration-boundary checks.
export function customToolCatalog(count = 100) {
  return Array.from({length: count}, (_,index) => ({
    name: `fixture_custom_${String(index).padStart(3, '0')}`,
    description: `Controlled custom integration action ${index}. `
      + 'Metadata describing fields and supported operations. '.repeat(8),
    parameters: {type: 'object', properties: Object.fromEntries(Array.from({length: 12}, (_,field) =>
      ['field_' + field, {type: 'string', description: 'A controlled synthetic integration parameter; no user records or remote calls.'}]))},
  }));
}
