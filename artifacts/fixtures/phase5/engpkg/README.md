# quota-router (Fixture)

Der Router löst pro Scope ein LeaseLimit auf. `scope` bleibt beim Upgrade gleich,
`scope_version` erhöht sich. Nach einem Scope-Upgrade darf nie ein Lease mit
älterer scope_version zurückgegeben werden.
