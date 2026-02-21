"""graphql query templates for uniswap v3 and aave v3 subgraphs."""

UNISWAP_TOP_POOLS = """
query TopPools($first: Int!) {
  pools(
    first: $first
    orderBy: totalValueLockedUSD
    orderDirection: desc
    where: { volumeUSD_gt: "10000", txCount_gt: "100" }
  ) {
    id
    token0 {
      id
      symbol
      decimals
    }
    token1 {
      id
      symbol
      decimals
    }
    feeTier
    tick
    sqrtPrice
    liquidity
    totalValueLockedUSD
  }
}
"""

UNISWAP_SWAPS = """
query Swaps($pool: String!, $cursor: String!, $timestamp_gte: BigInt!, $first: Int!) {
  swaps(
    first: $first
    orderBy: id
    orderDirection: asc
    where: {
      pool: $pool
      id_gt: $cursor
      timestamp_gte: $timestamp_gte
    }
  ) {
    id
    timestamp
    pool {
      id
    }
    sender
    recipient
    amount0
    amount1
    sqrtPriceX96
    tick
    liquidity
    logIndex
  }
}
"""

UNISWAP_MINTS = """
query Mints($pool: String!, $cursor: String!, $timestamp_gte: BigInt!, $first: Int!) {
  mints(
    first: $first
    orderBy: id
    orderDirection: asc
    where: {
      pool: $pool
      id_gt: $cursor
      timestamp_gte: $timestamp_gte
    }
  ) {
    id
    timestamp
    pool {
      id
    }
    owner
    sender
    tickLower
    tickUpper
    amount
    amount0
    amount1
    logIndex
  }
}
"""

UNISWAP_BURNS = """
query Burns($pool: String!, $cursor: String!, $timestamp_gte: BigInt!, $first: Int!) {
  burns(
    first: $first
    orderBy: id
    orderDirection: asc
    where: {
      pool: $pool
      id_gt: $cursor
      timestamp_gte: $timestamp_gte
    }
  ) {
    id
    timestamp
    pool {
      id
    }
    owner
    tickLower
    tickUpper
    amount
    amount0
    amount1
    logIndex
  }
}
"""

UNISWAP_FLASHES = """
query Flashes($pool: String!, $cursor: String!, $timestamp_gte: BigInt!, $first: Int!) {
  flashes(
    first: $first
    orderBy: id
    orderDirection: asc
    where: {
      pool: $pool
      id_gt: $cursor
      timestamp_gte: $timestamp_gte
    }
  ) {
    id
    timestamp
    pool {
      id
    }
    sender
    recipient
    amount0
    amount1
    amountUSD
    logIndex
  }
}
"""

UNISWAP_EVENT_QUERIES: dict[str, tuple[str, str]] = {
    "swaps":   (UNISWAP_SWAPS,   "swaps"),
    "mints":   (UNISWAP_MINTS,   "mints"),
    "burns":   (UNISWAP_BURNS,   "burns"),
    "flashes": (UNISWAP_FLASHES, "flashes"),
}

AAVE_TOP_RESERVES = """
query TopReserves($first: Int!) {
  reserves(
    first: $first
    orderBy: totalLiquidity
    orderDirection: desc
    where: { isActive: true }
  ) {
    id
    symbol
    name
    decimals
    totalLiquidity
    totalCurrentVariableDebt
    totalPrincipalStableDebt
    liquidityRate
    variableBorrowRate
    stableBorrowRate
    availableLiquidity
    utilizationRate
    underlyingAsset
  }
}
"""

AAVE_SUPPLIES = """
query Supplies($reserve: String!, $cursor: String!, $timestamp_gte: Int!, $first: Int!) {
  supplies(
    first: $first
    orderBy: id
    orderDirection: asc
    where: {
      reserve: $reserve
      id_gt: $cursor
      timestamp_gte: $timestamp_gte
    }
  ) {
    id
    timestamp
    reserve {
      id
      symbol
    }
    user {
      id
    }
    amount
    caller {
      id
    }
  }
}
"""

AAVE_BORROWS = """
query Borrows($reserve: String!, $cursor: String!, $timestamp_gte: Int!, $first: Int!) {
  borrows(
    first: $first
    orderBy: id
    orderDirection: asc
    where: {
      reserve: $reserve
      id_gt: $cursor
      timestamp_gte: $timestamp_gte
    }
  ) {
    id
    timestamp
    reserve {
      id
      symbol
    }
    user {
      id
    }
    amount
    borrowRate
    borrowRateMode
    caller {
      id
    }
  }
}
"""

AAVE_REPAYS = """
query Repays($reserve: String!, $cursor: String!, $timestamp_gte: Int!, $first: Int!) {
  repays(
    first: $first
    orderBy: id
    orderDirection: asc
    where: {
      reserve: $reserve
      id_gt: $cursor
      timestamp_gte: $timestamp_gte
    }
  ) {
    id
    timestamp
    reserve {
      id
      symbol
    }
    user {
      id
    }
    repayer {
      id
    }
    amount
    useATokens
  }
}
"""

AAVE_FLASH_LOANS = """
query FlashLoans($reserve: String!, $cursor: String!, $timestamp_gte: Int!, $first: Int!) {
  flashLoans(
    first: $first
    orderBy: id
    orderDirection: asc
    where: {
      reserve: $reserve
      id_gt: $cursor
      timestamp_gte: $timestamp_gte
    }
  ) {
    id
    timestamp
    reserve {
      id
      symbol
    }
    initiator {
      id
    }
    target {
      id
    }
    amount
    totalFee
  }
}
"""

AAVE_LIQUIDATIONS = """
query Liquidations($reserve: String!, $cursor: String!, $timestamp_gte: Int!, $first: Int!) {
  liquidationCalls(
    first: $first
    orderBy: id
    orderDirection: asc
    where: {
      collateralReserve: $reserve
      id_gt: $cursor
      timestamp_gte: $timestamp_gte
    }
  ) {
    id
    timestamp
    collateralReserve {
      id
      symbol
    }
    principalReserve {
      id
      symbol
    }
    user {
      id
    }
    liquidator {
      id
    }
    collateralAmount
    principalAmount
  }
}
"""

AAVE_EVENT_QUERIES: dict[str, tuple[str, str]] = {
    "supplies":      (AAVE_SUPPLIES,      "supplies"),
    "borrows":       (AAVE_BORROWS,       "borrows"),
    "repays":        (AAVE_REPAYS,        "repays"),
    "flash_loans":   (AAVE_FLASH_LOANS,   "flashLoans"),
    "liquidations":  (AAVE_LIQUIDATIONS,  "liquidationCalls"),
}
