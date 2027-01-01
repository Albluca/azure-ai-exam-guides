// =============================================================================
// Exam AI-300 Reference Bicep: Azure Machine Learning MLOps Workspace
// Provisions workspace + Storage + Key Vault + App Insights + ACR +
// Managed VNet / network isolation settings.
// =============================================================================

@description('Short prefix for all MLOps resources (lowercase letters/digits, 3-12 chars).')
@minLength(3)
@maxLength(12)
param prefix string = 'ai300ml'

@description('Azure region for deployment.')
param location string = resourceGroup().location

@description('Disable public network access for enterprise private-link deployments.')
@allowed([
  'Enabled'
  'Disabled'
])
param publicNetworkAccess string = 'Enabled'

var suffix = uniqueString(resourceGroup().id, prefix)

resource storageAccount 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: '${prefix}st${take(suffix, 8)}'
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    allowBlobPublicAccess: false
    minimumTlsVersion: 'TLS1_2'
    publicNetworkAccess: publicNetworkAccess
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

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: '${prefix}-appi-${take(suffix, 6)}'
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    publicNetworkAccessForIngestion: publicNetworkAccess
    publicNetworkAccessForQuery: publicNetworkAccess
  }
}

resource containerRegistry 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: '${prefix}acr${take(suffix, 8)}'
  location: location
  sku: { name: 'Standard' }
  properties: {
    adminUserEnabled: false // Enforce Managed Identity / AcrPull RBAC
    publicNetworkAccess: publicNetworkAccess
  }
}

resource mlWorkspace 'Microsoft.MachineLearningServices/workspaces@2024-04-01' = {
  name: '${prefix}-ws'
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  sku: {
    name: 'Basic'
    tier: 'Basic'
  }
  properties: {
    friendlyName: 'AI-300 MLOps Workspace'
    storageAccount: storageAccount.id
    keyVault: keyVault.id
    applicationInsights: appInsights.id
    containerRegistry: containerRegistry.id
    publicNetworkAccess: publicNetworkAccess
    managedNetwork: {
      isolationMode: publicNetworkAccess == 'Disabled' ? 'AllowOnlyApprovedOutbound' : 'Disabled'
    }
  }
}

output workspaceName string = mlWorkspace.name
output workspaceId string = mlWorkspace.id
output workspacePrincipalId string = mlWorkspace.identity.principalId
