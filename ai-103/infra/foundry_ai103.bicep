// =============================================================================
// Exam AI-103 Reference Bicep: Microsoft Foundry Resource, Project & Model
// Aligns with 2026 Microsoft Foundry IaC (CognitiveServices/accounts + projects)
// Deploy with:
//   az group create --name rg-ai103-demo --location eastus2
//   az deployment group create --resource-group rg-ai103-demo \
//     --template-file foundry_ai103.bicep \
//     --parameters foundryName=<unique-name> projectName=ai103-proj
// =============================================================================

@description('Globally unique Microsoft Foundry account name (2-64 chars, lowercase/digits/hyphens).')
@minLength(2)
@maxLength(64)
param foundryName string

@description('Project name created inside the Foundry resource.')
param projectName string = 'ai103-proj'

@description('Azure region supporting Foundry & target model SKUs.')
param location string = resourceGroup().location

@description('Set to Disabled when using Private Endpoints in production.')
@allowed([
  'Enabled'
  'Disabled'
])
param publicNetworkAccess string = 'Enabled'

@description('Model name and version to deploy into the Foundry resource.')
param modelName string = 'gpt-5-mini'
param modelVersion string = '2026-01-01'
param deploymentSkuName string = 'GlobalStandard'
param deploymentCapacity int = 30

// 1. Microsoft Foundry Account (AIServices with project management enabled)
resource foundryAccount 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: foundryName
  location: location
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    customSubDomainName: foundryName
    allowProjectManagement: true
    publicNetworkAccess: publicNetworkAccess
    disableLocalAuth: true // Enforce keyless Microsoft Entra ID / Managed Identity
  }
}

// 2. Microsoft Foundry Project (child resource for agents, evals & tracing)
resource foundryProject 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = {
  parent: foundryAccount
  name: projectName
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    displayName: projectName
    description: 'AI-103 developer project for agents, RAG, and Content Understanding'
  }
}

// 3. Model Deployment (GlobalStandard for lowest cost / highest baseline quota)
resource modelDeployment 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  parent: foundryAccount
  name: modelName
  sku: {
    name: deploymentSkuName
    capacity: deploymentCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: modelName
      version: modelVersion
    }
  }
}

// RBAC Note (assign outside or via module using principalId):
// - Developers/apps calling models & agents: "Azure AI User"
// - Callers configuring Content Understanding defaults: "Cognitive Services User"

output foundryAccountId string = foundryAccount.id
output foundryProjectPrincipalId string = foundryProject.identity.principalId
output foundryProjectEndpoint string = 'https://${foundryName}.services.ai.azure.com/api/projects/${projectName}'
output deployedModelName string = modelDeployment.name
