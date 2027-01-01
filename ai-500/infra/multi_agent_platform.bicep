// =============================================================================
// Exam AI-500 Reference Bicep: Production Multi-Agent Platform Architecture
// Provisions:
//   - Microsoft Foundry account + project + Agents capability host (keyless)
//   - Azure Key Vault (RBAC-enabled secrets & certificate rotation)
//   - Azure Cosmos DB (tenant-isolated multi-tier session/team state)
//   - Azure API Management (governed MCP tool gateway)
//   - Azure Container Apps (elastic stateful orchestrator runtime)
// =============================================================================

@description('Short lowercase prefix for resource names (3-10 chars).')
@minLength(3)
@maxLength(10)
param prefix string = 'ai500ma'

@description('Azure region supporting Foundry Agents and APIM.')
param location string = resourceGroup().location

@description('Publisher email metadata required by API Management.')
param apimPublisherEmail string = 'platform-ops@example.com'

@description('Disable public network access for Zero Trust / Private Link environments.')
@allowed([
  'Enabled'
  'Disabled'
])
param publicNetworkAccess string = 'Enabled'

var suffix = uniqueString(resourceGroup().id, prefix)
var foundryName = '${prefix}-fndry-${take(suffix, 6)}'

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
  name: 'multi-agent-prod'
  location: location
  identity: { type: 'SystemAssigned' }
  properties: {
    displayName: 'Multi-Agent Prod Project'
    description: 'AI-500 multi-agent orchestration, tracing & red teaming project'
  }
}

resource capabilityHost 'Microsoft.CognitiveServices/accounts/projects/capabilityHosts@2025-06-01' = {
  parent: foundryProject
  name: 'agents-cap-host'
  properties: {
    capabilityHostKind: 'Agents'
  }
}

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: '${prefix}-kv-${take(suffix, 6)}'
  location: location
  properties: {
    sku: { family: 'A', name: 'standard' }
    tenantId: subscription().tenantId
    enableRbacAuthorization: true
    publicNetworkAccess: publicNetworkAccess
  }
}

resource cosmosAccount 'Microsoft.DocumentDB/databaseAccounts@2024-05-15' = {
  name: '${prefix}-cosmos-${take(suffix, 6)}'
  location: location
  kind: 'GlobalDocumentDB'
  properties: {
    databaseAccountOfferType: 'Standard'
    locations: [
      {
        locationName: location
        failoverPriority: 0
      }
    ]
    disableLocalAuth: true // Enforce Entra ID / Managed Identity RBAC
    publicNetworkAccess: publicNetworkAccess
  }
}

resource apimGateway 'Microsoft.ApiManagement/service@2024-05-01' = {
  name: '${prefix}-apim-${take(suffix, 6)}'
  location: location
  sku: {
    name: 'Basicv2'
    capacity: 1
  }
  identity: { type: 'SystemAssigned' }
  properties: {
    publisherEmail: apimPublisherEmail
    publisherName: 'Multi-Agent Platform Team'
    publicNetworkAccess: publicNetworkAccess
  }
}

resource acaEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: '${prefix}-acaenv-${take(suffix, 6)}'
  location: location
  properties: {}
}

resource orchestratorApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${prefix}-orchestrator'
  location: location
  identity: { type: 'SystemAssigned' }
  properties: {
    managedEnvironmentId: acaEnv.id
    configuration: {
      activeRevisionsMode: 'Multiple' // Enables canary / blue-green revision traffic splits
      ingress: {
        external: false
        targetPort: 8080
      }
    }
    template: {
      containers: [
        {
          name: 'orchestrator'
          image: 'mcr.microsoft.com/k8se/quickstart:latest'
          resources: {
            cpu: json('1.0')
            memory: '2Gi'
          }
          env: [
            {
              name: 'FOUNDRY_PROJECT_ENDPOINT'
              value: 'https://${foundryName}.services.ai.azure.com/api/projects/multi-agent-prod'
            }
          ]
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: 10
      }
    }
  }
}

output foundryProjectEndpoint string = 'https://${foundryName}.services.ai.azure.com/api/projects/multi-agent-prod'
output orchestratorPrincipalId string = orchestratorApp.identity.principalId
output keyVaultId string = keyVault.id
output cosmosEndpoint string = cosmosAccount.properties.documentEndpoint
output apimGatewayUrl string = apimGateway.properties.gatewayUrl
