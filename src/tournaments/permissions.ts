import type {
  Match,
  Organization,
  OrganizationMember,
  OrganizationMemberRole,
  Tournament,
  TournamentInput,
  User,
} from '@/lib/api'

export type TournamentOrganizationAccess = {
  organization: Organization
  activeMember: boolean
  memberRole: OrganizationMemberRole | null
}

export type TournamentPermissions = {
  individualOwner: boolean
  organizationOwner: boolean
  organizationAdmin: boolean
  organizationManager: boolean
  manageSettings: boolean
  manageRegistrations: boolean
  manageFixtures: boolean
  viewManagement: boolean
  overrideScores: boolean
}

const noPermissions: TournamentPermissions = {
  individualOwner: false,
  organizationOwner: false,
  organizationAdmin: false,
  organizationManager: false,
  manageSettings: false,
  manageRegistrations: false,
  manageFixtures: false,
  viewManagement: false,
  overrideScores: false,
}

const fullPermissions = (overrides: Partial<TournamentPermissions> = {}): TournamentPermissions => ({
  ...noPermissions,
  organizationOwner: false,
  organizationAdmin: false,
  manageSettings: true,
  manageRegistrations: true,
  manageFixtures: true,
  viewManagement: true,
  overrideScores: true,
  ...overrides,
})

export function tournamentPermissionsFor(
  user: User | null,
  tournament: Tournament,
  organizationAccess: TournamentOrganizationAccess | null = null,
): TournamentPermissions {
  if (!user) return noPermissions
  if (user.role === 'admin') return fullPermissions()
  if (tournament.owner_user?.id === user.id) {
    return fullPermissions({ individualOwner: true })
  }

  const owningOrganization = tournament.owner_organization
  if (
    !owningOrganization ||
    !organizationAccess ||
    organizationAccess.organization.id !== owningOrganization.id ||
    organizationAccess.organization.status !== 'active'
  ) {
    return noPermissions
  }

  const organizationOwner = organizationAccess.organization.owner_user_id === user.id
  if (organizationOwner) {
    return fullPermissions({ organizationOwner: true })
  }

  const activeMember = organizationAccess.activeMember
  const memberRole = activeMember ? organizationAccess.memberRole : null
  const organizationAdmin = memberRole === 'admin'
  const organizationManager = memberRole === 'manager'
  const viewManagement = activeMember

  return {
    ...noPermissions,
    organizationAdmin,
    organizationManager,
    manageSettings: organizationAdmin,
    manageRegistrations: organizationAdmin || organizationManager,
    manageFixtures: organizationAdmin,
    viewManagement,
    overrideScores: organizationAdmin,
  }
}

export function canCreateIndividualTournament(user: User | null): boolean {
  return user?.role === 'organizer' || user?.role === 'admin'
}

export function canCreateOrganizationTournament(
  user: User | null,
  organization: Organization,
  membership: OrganizationMember | null,
): boolean {
  if (!user || organization.status !== 'active') return false
  if (organization.owner_user_id === user.id) return true
  return (
    membership?.user_id === user.id &&
    membership.status === 'active' &&
    membership.role === 'admin'
  )
}

export function tournamentInputForOwner(
  input: Omit<TournamentInput, 'owner_organization_id'>,
  ownerOrganizationId?: number,
): TournamentInput {
  return ownerOrganizationId === undefined
    ? input
    : { ...input, owner_organization_id: ownerOrganizationId }
}

export function canEnterAssignedResult(user: User | null, match: Match): boolean {
  return (
    user?.role === 'scorer' &&
    match.scorer?.id === user.id &&
    match.status !== 'completed'
  )
}
