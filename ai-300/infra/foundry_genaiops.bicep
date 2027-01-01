// =============================================================================
// Exam AI-300 Reference Bicep: Microsoft Foundry GenAIOps Infrastructure
// Highlights the exam-critical split between provisioning caller roles and
// runtime project managed identity data-plane RBAC roles + PTU/Standard SKU.
// =============================================================================

@description('Globally unique Microsoft Foundry resource name.')
param foundryName string

@description('Foundry project name for GenAIOps evaluations, tracing & agents.')
param projectName string = 'genaiops-prod'

@description('Azure region.')
param location string = resourceGroup().location

@description('Deployment SKU: GlobalStandard (PAYG) or ProvisionedManaged (PTU).')
@allowed([
  'GlobalStandard'
  'ProvisionedManaged'
])
param deploymentSkuName string = 'GlobalStandard'

@description('Model capacity (TPM units for Standard, or PTUs for ProvisionedManaged).')
param deploymentCapacity int = 50

@description('Set to Disabled when isolating behind Private Link.')
@allowed([
  'Enabled'
  'Disabled'
])
param publicNetworkAccess string = 'Enabled'

resource foundryAccount 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: foundryName
  location: location
  kind: 'AIServices'
  sku: { name: 'S0' }
  identity: { type: 'SystemAssigned' }
  properties: {
    customSubDomainName: foundryName
    allowProjectManagement: true
    publicNetworkAccess: publicNetworkAccess
    disableLocalAuth: true
  }
}

resource foundryProject 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = {
  parent: foundryAccount
  name: projectName
  location: location
  identity: { type: 'SystemAssigned' }
  properties: {
    displayName: projectName
    description: 'AI-300 GenAIOps production project'
  }
}

resource capabilityHost 'Microsoft.CognitiveServices/accounts/projects/capabilityHosts@2025-06-01' = {
  parent: foundryProject
  name: 'agents-capability-host'
  properties: {
    capabilityHostKind: 'Agents'
  }
}

resource prodDeployment 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  parent: foundryAccount
  name: 'gpt-5-mini-prod'
  sku: {
    name: deploymentSkuName
    capacity: deploymentCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-5-mini'
      version: '2026-01-01'
    }
  }
}

// Built-in Role Definition IDs (Reference for RBAC split):
// - Provisioning caller roles (required BEFORE deploying agent capability hosts):
//     * Storage Blob Data Contributor : ba92f5b4-2d11-453d-a403-e96b0029c9fe
//     * Cosmos DB Operator            : 230815da-be43-4aae-9cb4-875f7bd000aa
// - Runtime project managed identity role (required AFTER provisioning):
//     * Azure AI User                 : 53ca6127-db72-4b80-b1b0-d745d6d5456d
var azureAiUserRoleId = '53ca6127-db72-4b80-b1b0-d745d6d5456d'

resource projectRuntimeRbac 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(foundryAccount.id, foundryProject.id, azureAiUserRoleId)
  scope: foundryAccount
  properties: {
    principalId: foundryProject.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', azureAiUserRoleId)
  }
}

output foundryProjectEndpoint string = 'https://${foundryName}.services.ai.azure.com/api/projects/${projectName}'
output deploymentName string = prodDeployment.name
output projectPrincipalId string = foundryProject.identity.principalId
