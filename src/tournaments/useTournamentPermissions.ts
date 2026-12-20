import { useEffect, useState } from 'react'
import {
  ApiError,
  organizationsApi,
  type Organization,
  type OrganizationMember,
  type User,
} from '@/lib/api'
import { useAuth } from '@/lib/auth'
import {
  canCreateOrganizationTournament,
  tournamentPermissionsFor,
  type TournamentOrganizationAccess,
  type TournamentPermissions,
} from './permissions'
import type { Tournament } from '@/lib/api'

type PermissionState = {
  key: string
  permissions: TournamentPermissions
  loading: boolean
  error: Error | null
}

type CreationAccessState = {
  userId: number | null
  organizations: Organization[]
  loading: boolean
  error: Error | null
}

function asError(error: unknown): Error {
  return error instanceof Error ? error : new Error('Unable to verify organization permissions.')
}

async function getTournamentOrganizationAccess(
  user: User,
  organizationId: number,
): Promise<TournamentOrganizationAccess | null> {
  const organizations = await organizationsApi.list()
  const organization = organizations.find(
    (item) => item.id === organizationId && item.status === 'active',
  )
  if (!organization) return null
  if (organization.owner_user_id === user.id) {
    return { organization, activeMember: false, memberRole: null }
  }

  try {
    const members = await organizationsApi.members(organization.id)
    const membership = members.find((member) => member.user_id === user.id)
    const activeMember = membership?.status === 'active'
    return {
      organization,
      activeMember,
      memberRole: activeMember ? membership.role : null,
    }
  } catch (error) {
    if (error instanceof ApiError && error.status === 403) {
      // The active organization list confirms membership; this endpoint excludes staff from role details.
      return { organization, activeMember: true, memberRole: null }
    }
    throw error
  }
}

async function loadEligibleOrganizations(user: User): Promise<Organization[]> {
  const organizations = await organizationsApi.list()
  const eligible = await Promise.all(
    organizations
      .filter((organization) => organization.status === 'active')
      .map(async (organization) => {
        if (canCreateOrganizationTournament(user, organization, null)) return organization

        try {
          const members = await organizationsApi.members(organization.id)
          const membership = members.find((member) => member.user_id === user.id) ?? null
          return canCreateOrganizationTournament(user, organization, membership)
            ? organization
            : null
        } catch (error) {
          if (error instanceof ApiError && error.status === 403) return null
          throw error
        }
      }),
  )
  return eligible.filter((organization): organization is Organization => organization !== null)
}

export function useTournamentPermissions(tournament: Tournament) {
  const { user } = useAuth()
  const role = user?.role
  const organizationId = tournament.owner_organization?.id ?? null
  const key = `${user?.id ?? 'anonymous'}:${role ?? ''}:${tournament.id}:${organizationId ?? ''}:${tournament.owner_user?.id ?? ''}`
  const immediate = !user || user.role === 'admin' || !organizationId || tournament.owner_user?.id === user.id
  const [state, setState] = useState<PermissionState>({
    key: '',
    permissions: tournamentPermissionsFor(user, tournament),
    loading: !immediate,
    error: null,
  })

  useEffect(() => {
    let active = true
    const set = (next: PermissionState) => {
      if (active) setState(next)
    }

    if (immediate || !user || organizationId === null) {
      set({
        key,
        permissions: tournamentPermissionsFor(user, tournament),
        loading: false,
        error: null,
      })
      return () => {
        active = false
      }
    }

    set({
      key,
      permissions: tournamentPermissionsFor(user, tournament),
      loading: true,
      error: null,
    })
    getTournamentOrganizationAccess(user, organizationId)
      .then((organizationAccess) => {
        set({
          key,
          permissions: tournamentPermissionsFor(user, tournament, organizationAccess),
          loading: false,
          error: null,
        })
      })
      .catch((error: unknown) => {
        set({
          key,
          permissions: tournamentPermissionsFor(user, tournament),
          loading: false,
          error: asError(error),
        })
      })

    return () => {
      active = false
    }
  }, [
    immediate,
    key,
    organizationId,
    role,
    tournament.id,
    tournament.owner_organization?.id,
    tournament.owner_user?.id,
    user?.id,
  ])

  if (state.key === key) return state
  return {
    key,
    permissions: tournamentPermissionsFor(user, tournament),
    loading: !immediate,
    error: null,
  }
}

export function useTournamentCreationAccess(user: User | null) {
  const [state, setState] = useState<CreationAccessState>({
    userId: null,
    organizations: [],
    loading: false,
    error: null,
  })

  useEffect(() => {
    let active = true
    if (!user) {
      setState({ userId: null, organizations: [], loading: false, error: null })
      return () => {
        active = false
      }
    }

    setState({ userId: user.id, organizations: [], loading: true, error: null })
    loadEligibleOrganizations(user)
      .then((organizations) => {
        if (active) setState({ userId: user.id, organizations, loading: false, error: null })
      })
      .catch((error: unknown) => {
        if (active) {
          setState({
            userId: user.id,
            organizations: [],
            loading: false,
            error: asError(error),
          })
        }
      })
    return () => {
      active = false
    }
  }, [user?.id])

  if (state.userId === (user?.id ?? null)) return state
  return {
    userId: user?.id ?? null,
    organizations: [],
    loading: Boolean(user),
    error: null,
  }
}
