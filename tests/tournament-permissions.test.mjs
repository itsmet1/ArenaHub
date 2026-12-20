import assert from 'node:assert/strict'
import test from 'node:test'
import {
  canCreateIndividualTournament,
  canCreateOrganizationTournament,
  canEnterAssignedResult,
  tournamentInputForOwner,
  tournamentPermissionsFor,
} from '../src/tournaments/permissions.ts'

const user = (id, role = 'viewer') => ({ id, role })
const organization = (id = 7, ownerUserId = 11, status = 'active') => ({
  id,
  owner_user_id: ownerUserId,
  status,
})
const tournament = (ownerUser = null, ownerOrganization = null) => ({
  id: 21,
  organizer: { id: 31, name: 'Creator' },
  owner_user: ownerUser,
  owner_organization: ownerOrganization,
})
const membership = (role, status = 'active', userId = 12) => ({
  user_id: userId,
  role,
  status,
})
const access = (org, memberRole, activeMember = true) => ({
  organization: org,
  memberRole,
  activeMember,
})

test('individual ownership is separate from creator attribution', () => {
  const actualOwner = tournamentPermissionsFor(
    user(44),
    tournament({ id: 44, name: 'Owner' }),
  )
  const formerCreator = tournamentPermissionsFor(user(31), tournament({ id: 44 }))

  assert.equal(actualOwner.manageSettings, true)
  assert.equal(actualOwner.manageFixtures, true)
  assert.equal(formerCreator.manageSettings, false)
  assert.equal(formerCreator.manageRegistrations, false)
})

test('organization owner and active admin receive elevated capabilities', () => {
  const org = organization()
  const owned = tournament(null, { id: org.id })
  const owner = tournamentPermissionsFor(user(org.owner_user_id), owned, access(org, null, false))
  const admin = tournamentPermissionsFor(
    user(12),
    owned,
    access(org, 'admin'),
  )

  assert.equal(owner.manageSettings, true)
  assert.equal(owner.overrideScores, true)
  assert.equal(admin.manageFixtures, true)
  assert.equal(admin.manageRegistrations, true)
})

test('manager and staff permissions are limited to their organization capabilities', () => {
  const org = organization()
  const owned = tournament(null, { id: org.id })
  const manager = tournamentPermissionsFor(user(12), owned, access(org, 'manager'))
  const staff = tournamentPermissionsFor(user(13), owned, access(org, 'staff'))

  assert.equal(manager.manageRegistrations, true)
  assert.equal(manager.manageSettings, false)
  assert.equal(manager.manageFixtures, false)
  assert.equal(manager.overrideScores, false)
  assert.equal(staff.viewManagement, true)
  assert.equal(staff.manageRegistrations, false)
  assert.equal(staff.manageFixtures, false)
})

test('inactive, invited, and suspended organization access fails closed', () => {
  const activeOrg = organization()
  const owned = tournament(null, { id: activeOrg.id })
  const invited = tournamentPermissionsFor(
    user(12),
    owned,
    access(activeOrg, null, false),
  )
  const suspendedOrg = organization(activeOrg.id, activeOrg.owner_user_id, 'suspended')
  const suspended = tournamentPermissionsFor(
    user(12),
    owned,
    access(suspendedOrg, 'admin'),
  )

  assert.equal(invited.viewManagement, false)
  assert.equal(invited.manageSettings, false)
  assert.equal(suspended.manageFixtures, false)
})

test('platform admin retains full capabilities independent of ownership', () => {
  const permissions = tournamentPermissionsFor(user(99, 'admin'), tournament())

  assert.equal(permissions.manageSettings, true)
  assert.equal(permissions.manageRegistrations, true)
  assert.equal(permissions.manageFixtures, true)
  assert.equal(permissions.overrideScores, true)
})

test('organization tournament creation requires ownership or active admin membership', () => {
  const org = organization()

  assert.equal(canCreateIndividualTournament(user(2, 'organizer')), true)
  assert.equal(canCreateOrganizationTournament(user(11), org, null), true)
  assert.equal(canCreateOrganizationTournament(user(12), org, membership('admin')), true)
  assert.equal(canCreateOrganizationTournament(user(12, 'organizer'), org, null), false)
  assert.equal(
    canCreateOrganizationTournament(user(12), org, membership('manager')),
    false,
  )
  assert.equal(
    canCreateOrganizationTournament(user(12), org, membership('staff')),
    false,
  )
  assert.equal(
    canCreateOrganizationTournament(user(12), org, membership('admin', 'invited')),
    false,
  )
  assert.equal(
    canCreateOrganizationTournament(user(11), organization(7, 11, 'suspended'), null),
    false,
  )
})

test('owner request builder preserves individual payload and adds only organization id when selected', () => {
  const base = { name: 'Cup', sport: 'football' }

  assert.deepEqual(tournamentInputForOwner(base), base)
  assert.deepEqual(tournamentInputForOwner(base, 7), { ...base, owner_organization_id: 7 })
})

test('assigned scorers may enter an unfinished result but not override a completed one', () => {
  assert.equal(
    canEnterAssignedResult(user(20, 'scorer'), { scorer: { id: 20 }, status: 'scheduled' }),
    true,
  )
  assert.equal(
    canEnterAssignedResult(user(21, 'scorer'), { scorer: { id: 20 }, status: 'scheduled' }),
    false,
  )
  assert.equal(
    canEnterAssignedResult(user(20, 'scorer'), { scorer: { id: 20 }, status: 'completed' }),
    false,
  )
})
