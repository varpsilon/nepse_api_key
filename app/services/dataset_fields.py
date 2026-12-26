"""Observed upstream field schemas (generated from live ShareHub/Arthakendra payloads).

These lists document every field available in each public dataset. The raw
endpoints always pass through the upstream payload verbatim, so new fields
added upstream will appear automatically even before this file is refreshed.
"""
from __future__ import annotations

KNOWN_FIELDS: dict[str, dict[str, list[str]]] = {
    'announcements': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['id', 'title', 'symbol', 'securityName', 'iconUrl', 'subTitle', 'details', 'announcementDate', 'attachmentUrl', 'newsUrl', 'isEvent', 'eventDate', 'source', 'category', 'type', 'time'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].id', 'content[].title', 'content[].symbol', 'content[].securityName', 'content[].iconUrl', 'content[].subTitle', 'content[].details', 'content[].announcementDate', 'content[].attachmentUrl', 'content[].newsUrl', 'content[].isEvent', 'content[].eventDate', 'content[].source', 'content[].category', 'content[].type', 'content[].time', 'hasPrevious', 'hasNext'],
    },
    'broker-mini-analysis': {
        'topFields': [],
        'fields': ['thirtyDaysTurnover', 'latestTurnover', 'totalBranches', 'averageRating', 'totalRatings', 'averageShareTransferDays', 'averageCashDepositDays', 'id', 'code', 'slug', 'name', 'imageUrl', 'tmsUrl'],
        'nestedFields': ['[]', '[].thirtyDaysTurnover', '[].latestTurnover', '[].totalBranches', '[].averageRating', '[].totalRatings', '[].averageShareTransferDays', '[].averageCashDepositDays', '[].id', '[].code', '[].slug', '[].name', '[].imageUrl', '[].tmsUrl'],
    },
    'broker-ratings': {
        'topFields': [],
        'fields': ['id', 'brokerId', 'brokerCode', 'brokerName', 'userId', 'userName', 'userImageUrl', 'rating', 'averageShareTransferDays', 'averageCashDepositDays', 'comment', 'createdDate', 'timeAgo'],
        'nestedFields': ['[]', '[].id', '[].brokerId', '[].brokerCode', '[].brokerName', '[].userId', '[].userName', '[].userImageUrl', '[].rating', '[].averageShareTransferDays', '[].averageCashDepositDays', '[].comment', '[].createdDate', '[].timeAgo'],
    },
    'brokers': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['id', 'code', 'tmsUrl', 'name', 'imageUrl', 'website', 'address', 'brokerContacts'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].id', 'content[].code', 'content[].tmsUrl', 'content[].name', 'content[].imageUrl', 'content[].website', 'content[].address', 'content[].brokerContacts', 'content[].brokerContacts[]', 'content[].brokerContacts[].id', 'content[].brokerContacts[].name', 'content[].brokerContacts[].contactNumber', 'hasPrevious', 'hasNext'],
    },
    'brokers-all': {
        'topFields': [],
        'fields': ['id', 'code', 'slug', 'name', 'imageUrl', 'tmsUrl'],
        'nestedFields': ['[]', '[].id', '[].code', '[].slug', '[].name', '[].imageUrl', '[].tmsUrl'],
    },
    'bulk-transactions': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['contractId', 'symbol', 'name', 'iconUrl', 'quantity', 'rate', 'amount', 'buyerBrokerId', 'buyerBrokerName', 'sellerBrokerId', 'sellerBrokerName', 'tradedTime'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].contractId', 'content[].symbol', 'content[].name', 'content[].iconUrl', 'content[].quantity', 'content[].rate', 'content[].amount', 'content[].buyerBrokerId', 'content[].buyerBrokerName', 'content[].sellerBrokerId', 'content[].sellerBrokerName', 'content[].tradedTime', 'hasPrevious', 'hasNext'],
    },
    'bulk-transactions-mkt': {
        'topFields': ['content', 'date', 'info', 'infoUrl'],
        'fields': ['startContractId', 'endContractId', 'stockSymbol', 'iconUrl', 'type', 'quantity', 'openPrice', 'closePrice', 'averagePrice', 'amount', 'transactions', 'changePercent', 'lastTransactionTime', 'brokerId'],
        'nestedFields': ['content', 'content[]', 'content[].startContractId', 'content[].endContractId', 'content[].stockSymbol', 'content[].iconUrl', 'content[].type', 'content[].quantity', 'content[].openPrice', 'content[].closePrice', 'content[].averagePrice', 'content[].amount', 'content[].transactions', 'content[].changePercent', 'content[].lastTransactionTime', 'content[].brokerId', 'date', 'info', 'infoUrl'],
    },
    'circuit-setup': {
        'topFields': [],
        'fields': ['symbol', 'name', 'iconUrl', 'ltp', 'prClose', 'change', 'changePercent', 'averagePrice', 'averagePercent', 'ltpTime', 'positiveBase', 'negativeBase', 'positiveHit', 'positiveHitTime', 'high', 'highPercent', 'highBrokerId', 'highBrokerName', 'negativeHit', 'negativeHitTime', 'low', 'lowPercent', 'lowBrokeId', 'lowBrokerName', 'positiveComplete', 'negativeComplete', 'positiveDiff', 'negativeDiff', 'highLowDiff', 'highLtpDiff', 'lowLtpDiff'],
        'nestedFields': ['[]', '[].symbol', '[].name', '[].iconUrl', '[].ltp', '[].prClose', '[].change', '[].changePercent', '[].averagePrice', '[].averagePercent', '[].ltpTime', '[].positiveBase', '[].negativeBase', '[].positiveHit', '[].positiveHitTime', '[].high', '[].highPercent', '[].highBrokerId', '[].highBrokerName', '[].negativeHit', '[].negativeHitTime', '[].low', '[].lowPercent', '[].lowBrokeId', '[].lowBrokerName', '[].positiveComplete', '[].negativeComplete', '[].positiveDiff', '[].negativeDiff', '[].highLowDiff', '[].highLtpDiff', '[].lowLtpDiff'],
    },
    'company-list': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['id', 'sectorName', 'name', 'symbol', 'nepseId', 'website', 'email', 'imageUrl', 'contactNumbers', 'description', 'registrationNumber', 'activeStatus', 'sectorId'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].id', 'content[].sectorName', 'content[].name', 'content[].symbol', 'content[].nepseId', 'content[].website', 'content[].email', 'content[].imageUrl', 'content[].contactNumbers', 'content[].description', 'content[].registrationNumber', 'content[].activeStatus', 'content[].sectorId', 'hasPrevious', 'hasNext'],
    },
    'company-profile': {
        'topFields': ['todaysPriceData', 'securityData', 'generalInfo', 'faqs', 'dividendRightShareData', 'sectorContext', 'titles'],
        'fields': ['todaysPriceData', 'securityData', 'generalInfo', 'faqs', 'dividendRightShareData', 'sectorContext', 'titles'],
        'nestedFields': ['todaysPriceData', 'todaysPriceData.ltp', 'todaysPriceData.open', 'todaysPriceData.high', 'todaysPriceData.low', 'todaysPriceData.volume', 'todaysPriceData.turnover', 'todaysPriceData.totalTrades', 'todaysPriceData.change', 'todaysPriceData.changePercent', 'todaysPriceData.prClose', 'todaysPriceData.time', 'securityData', 'securityData.id', 'securityData.symbol', 'securityData.slug', 'securityData.name', 'securityData.sector', 'securityData.sectorId', 'securityData.sectorCode', 'securityData.companyStatus', 'securityData.logoUrl', 'securityData.website', 'securityData.email', 'securityData.description', 'securityData.netWorthBasePrice', 'securityData.highRangeDpr', 'securityData.nepseSecurityId', 'generalInfo', 'generalInfo.performanceValue', 'generalInfo.performanceValue.id', 'generalInfo.performanceValue.securityId', 'generalInfo.performanceValue.symbol', 'generalInfo.performanceValue.oneYearYield', 'generalInfo.performanceValue.eps', 'generalInfo.performanceValue.year', 'generalInfo.performanceValue.quarter', 'generalInfo.performanceValue.peRatio', 'generalInfo.performanceValue.bookValue', 'generalInfo.performanceValue.pricePerBookValue', 'generalInfo.performanceValue.updateLocked', 'generalInfo.valuation', 'generalInfo.valuation.fiscalYear', 'generalInfo.valuation.quarter', 'generalInfo.valuation.isAnnualReport', 'generalInfo.valuation.publishedDate', 'generalInfo.valuation.reportLabel', 'generalInfo.valuation.reportNote', 'generalInfo.valuation.eps', 'generalInfo.valuation.bookValue', 'generalInfo.valuation.peRatio', 'generalInfo.valuation.pricePerBookValue', 'generalInfo.valuation.oneYearYield', 'generalInfo.valuation.sectorName', 'generalInfo.valuation.rangesUpdatedAt', 'generalInfo.valuation.epsRange', 'generalInfo.valuation.epsRange.count', 'generalInfo.valuation.epsRange.min', 'generalInfo.valuation.epsRange.minSymbol', 'generalInfo.valuation.epsRange.max', 'generalInfo.valuation.epsRange.maxSymbol', 'generalInfo.valuation.epsRange.average', 'generalInfo.valuation.epsRange.median', 'generalInfo.valuation.epsRange.scaleMin', 'generalInfo.valuation.epsRange.scaleMax', 'generalInfo.valuation.epsRange.position', 'generalInfo.valuation.epsRange.averagePosition', 'generalInfo.valuation.epsRange.percentile', 'generalInfo.valuation.epsRange.benchmark', 'generalInfo.valuation.epsRange.benchmarkLabel', 'generalInfo.valuation.epsRange.benchmarkPosition', 'generalInfo.valuation.bookValueRange', 'generalInfo.valuation.bookValueRange.count', 'generalInfo.valuation.bookValueRange.min', 'generalInfo.valuation.bookValueRange.minSymbol', 'generalInfo.valuation.bookValueRange.max', 'generalInfo.valuation.bookValueRange.maxSymbol', 'generalInfo.valuation.bookValueRange.average', 'generalInfo.valuation.bookValueRange.median', 'generalInfo.valuation.bookValueRange.scaleMin', 'generalInfo.valuation.bookValueRange.scaleMax', 'generalInfo.valuation.bookValueRange.position', 'generalInfo.valuation.bookValueRange.averagePosition', 'generalInfo.valuation.bookValueRange.percentile', 'generalInfo.valuation.bookValueRange.benchmark', 'generalInfo.valuation.bookValueRange.benchmarkLabel', 'generalInfo.valuation.bookValueRange.benchmarkPosition', 'generalInfo.valuation.peRatioRange', 'generalInfo.valuation.peRatioRange.count', 'generalInfo.valuation.peRatioRange.min', 'generalInfo.valuation.peRatioRange.minSymbol', 'generalInfo.valuation.peRatioRange.max', 'generalInfo.valuation.peRatioRange.maxSymbol', 'generalInfo.valuation.peRatioRange.average', 'generalInfo.valuation.peRatioRange.median', 'generalInfo.valuation.peRatioRange.scaleMin', 'generalInfo.valuation.peRatioRange.scaleMax', 'generalInfo.valuation.peRatioRange.position', 'generalInfo.valuation.peRatioRange.averagePosition', 'generalInfo.valuation.peRatioRange.percentile', 'generalInfo.valuation.peRatioRange.benchmark', 'generalInfo.valuation.peRatioRange.benchmarkLabel', 'generalInfo.valuation.peRatioRange.benchmarkPosition', 'generalInfo.valuation.pricePerBookValueRange', 'generalInfo.valuation.pricePerBookValueRange.count', 'generalInfo.valuation.pricePerBookValueRange.min', 'generalInfo.valuation.pricePerBookValueRange.minSymbol', 'generalInfo.valuation.pricePerBookValueRange.max', 'generalInfo.valuation.pricePerBookValueRange.maxSymbol', 'generalInfo.valuation.pricePerBookValueRange.average', 'generalInfo.valuation.pricePerBookValueRange.median', 'generalInfo.valuation.pricePerBookValueRange.scaleMin', 'generalInfo.valuation.pricePerBookValueRange.scaleMax', 'generalInfo.valuation.pricePerBookValueRange.position', 'generalInfo.valuation.pricePerBookValueRange.averagePosition', 'generalInfo.valuation.pricePerBookValueRange.percentile', 'generalInfo.valuation.pricePerBookValueRange.benchmark', 'generalInfo.valuation.pricePerBookValueRange.benchmarkLabel', 'generalInfo.valuation.pricePerBookValueRange.benchmarkPosition', 'generalInfo.valuation.oneYearYieldRange', 'generalInfo.valuation.oneYearYieldRange.count', 'generalInfo.valuation.oneYearYieldRange.min', 'generalInfo.valuation.oneYearYieldRange.minSymbol', 'generalInfo.valuation.oneYearYieldRange.max', 'generalInfo.valuation.oneYearYieldRange.maxSymbol', 'generalInfo.valuation.oneYearYieldRange.average', 'generalInfo.valuation.oneYearYieldRange.median', 'generalInfo.valuation.oneYearYieldRange.scaleMin', 'generalInfo.valuation.oneYearYieldRange.scaleMax', 'generalInfo.valuation.oneYearYieldRange.position', 'generalInfo.valuation.oneYearYieldRange.averagePosition', 'generalInfo.valuation.oneYearYieldRange.percentile', 'generalInfo.valuation.oneYearYieldRange.benchmark', 'generalInfo.valuation.oneYearYieldRange.benchmarkLabel', 'generalInfo.valuation.oneYearYieldRange.benchmarkPosition', 'generalInfo.symbol', 'generalInfo.name', 'generalInfo.marketCap', 'generalInfo.floatCap', 'generalInfo.paidUpCapital', 'generalInfo.faceValue', 'generalInfo.listedShares', 'generalInfo.publicShares', 'generalInfo.promoterShares', 'generalInfo.localShares', 'generalInfo.fiftyTwoWeekHigh', 'generalInfo.fiftyTwoWeekHighAdj', 'generalInfo.fiftyTwoWeekLow', 'generalInfo.fiftyTwoWeekLowAdj', 'generalInfo.average120Days', 'generalInfo.average120DaysAdj', 'generalInfo.average180Days', 'generalInfo.average180DaysAdj', 'generalInfo.allTimeHigh', 'generalInfo.allTimeHighDate', 'generalInfo.allTimeHighAdj', 'generalInfo.allTimeHighAdjDate', 'generalInfo.allTimeLow', 'generalInfo.allTimeLowDate', 'generalInfo.allTimeLowAdj', 'generalInfo.allTimeLowAdjDate', 'generalInfo.listingDate', 'generalInfo.unlockingDate', 'generalInfo.description', 'generalInfo.unlocked', 'faqs', 'faqs[]', 'faqs[].question', 'faqs[].answer', 'dividendRightShareData', 'dividendRightShareData.lastDividend', 'dividendRightShareData.lastDividend.announcedDate', 'dividendRightShareData.lastDividend.bookClosureDate', 'dividendRightShareData.lastDividend.bonus', 'dividendRightShareData.lastDividend.cash', 'dividendRightShareData.lastDividend.total', 'dividendRightShareData.lastDividend.fiscalYear', 'dividendRightShareData.lastRightShare', 'sectorContext', 'sectorContext.rank', 'sectorContext.companyCount', 'sectorContext.sectorAveragePe', 'sectorContext.fiftyTwoWeekPositionPercent', 'titles'],
    },
    'dividends': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['id', 'symbol', 'name', 'iconUrl', 'bonus', 'cash', 'total', 'announcementDate', 'approvedDate', 'bookClosureDate', 'agmDate', 'listingDate', 'fiscalYear', 'status'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].id', 'content[].symbol', 'content[].name', 'content[].iconUrl', 'content[].bonus', 'content[].cash', 'content[].total', 'content[].announcementDate', 'content[].approvedDate', 'content[].bookClosureDate', 'content[].agmDate', 'content[].listingDate', 'content[].fiscalYear', 'content[].status', 'hasPrevious', 'hasNext'],
    },
    'featured-items': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['id', 'timerInSeconds', 'timerInfo', 'imageUrl', 'name', 'title', 'description', 'actionName', 'actionUrl', 'isActive', 'order', 'slotId', 'forPages', 'excludedPages', 'isPromoted', 'platform', 'type', 'hideForPremium', 'repeatInMinutes', 'dontShowAgainAllowed', 'expiryDate', 'timeFrom', 'timeTo'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].id', 'content[].timerInSeconds', 'content[].timerInfo', 'content[].imageUrl', 'content[].name', 'content[].title', 'content[].description', 'content[].actionName', 'content[].actionUrl', 'content[].isActive', 'content[].order', 'content[].slotId', 'content[].forPages', 'content[].excludedPages', 'content[].isPromoted', 'content[].platform', 'content[].type', 'content[].hideForPremium', 'content[].repeatInMinutes', 'content[].dontShowAgainAllowed', 'content[].expiryDate', 'content[].timeFrom', 'content[].timeTo', 'content[].forPages[]', 'content[].forPages[].url', 'content[].forPages[].exactMatch', 'hasPrevious', 'hasNext'],
    },
    'floorsheet': {
        'topFields': ['totalAmount', 'totalQty', 'totalTrades', 'pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['symbol', 'name', 'buyerMemberId', 'sellerMemberId', 'contractId', 'iconUrl', 'contractQuantity', 'contractRate', 'contractAmount', 'businessDate', 'buyerBrokerName', 'sellerBrokerName', 'tradeTime'],
        'nestedFields': ['totalAmount', 'totalQty', 'totalTrades', 'pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].symbol', 'content[].name', 'content[].buyerMemberId', 'content[].sellerMemberId', 'content[].contractId', 'content[].iconUrl', 'content[].contractQuantity', 'content[].contractRate', 'content[].contractAmount', 'content[].businessDate', 'content[].buyerBrokerName', 'content[].sellerBrokerName', 'content[].tradeTime', 'hasPrevious', 'hasNext'],
    },
    'floorsheet-v1': {
        'topFields': ['totalAmount', 'totalQty', 'floorsheets', 'totalTrades'],
        'fields': ['contractId', 'id', 'contractType', 'stockSymbol', 'buyerMemberId', 'sellerMemberId', 'contractQuantity', 'contractRate', 'contractAmount', 'businessDate', 'tradeBookId', 'stockId', 'buyerBrokerName', 'sellerBrokerName', 'tradeTime', 'securityName'],
        'nestedFields': ['totalAmount', 'totalQty', 'floorsheets', 'floorsheets.content', 'floorsheets.content[]', 'floorsheets.content[].contractId', 'floorsheets.content[].id', 'floorsheets.content[].contractType', 'floorsheets.content[].stockSymbol', 'floorsheets.content[].buyerMemberId', 'floorsheets.content[].sellerMemberId', 'floorsheets.content[].contractQuantity', 'floorsheets.content[].contractRate', 'floorsheets.content[].contractAmount', 'floorsheets.content[].businessDate', 'floorsheets.content[].tradeBookId', 'floorsheets.content[].stockId', 'floorsheets.content[].buyerBrokerName', 'floorsheets.content[].sellerBrokerName', 'floorsheets.content[].tradeTime', 'floorsheets.content[].securityName', 'floorsheets.totalPages', 'floorsheets.totalElements', 'floorsheets.number', 'totalTrades'],
    },
    'fundamental-industry-average': {
        'topFields': ['id', 'stockSymbol', 'iconUrl', 'dataAsOf', 'sectorId', 'sectorName', 'totalStocksInIndustry', 'availableQuarters', 'data', 'dataNotAvailable'],
        'fields': ['key', 'name', 'stockValue', 'industryAverageValue', 'lowerIsBetter', 'rank', 'reportedCount', 'industryMedianValue', 'industryMin', 'industryMax'],
        'nestedFields': ['id', 'stockSymbol', 'iconUrl', 'dataAsOf', 'sectorId', 'sectorName', 'totalStocksInIndustry', 'availableQuarters', 'availableQuarters[]', 'availableQuarters[].id', 'availableQuarters[].name', 'availableQuarters[].quarter', 'availableQuarters[].fiscalYear', 'availableQuarters[].selected', 'data', 'data[]', 'data[].key', 'data[].name', 'data[].stockValue', 'data[].industryAverageValue', 'data[].lowerIsBetter', 'data[].rank', 'data[].reportedCount', 'data[].industryMedianValue', 'data[].industryMin', 'data[].industryMin.stockSymbol', 'data[].industryMin.iconUrl', 'data[].industryMin.value', 'data[].industryMax', 'data[].industryMax.stockSymbol', 'data[].industryMax.iconUrl', 'data[].industryMax.value', 'dataNotAvailable'],
    },
    'fundamental-keys': {
        'topFields': [],
        'fields': ['key', 'name', 'dataType', 'preUnit', 'postUnit', 'position', 'isHighlighted', 'isDefault', 'lowerIsBetter', 'topics'],
        'nestedFields': ['[]', '[].key', '[].name', '[].dataType', '[].preUnit', '[].postUnit', '[].position', '[].isHighlighted', '[].isDefault', '[].lowerIsBetter', '[].topics', '[].topics[]'],
    },
    'fundamental-selected-quarters': {
        'topFields': [],
        'fields': ['id', 'symbol', 'iconUrl', 'fiscalYear', 'quarter', 'isAnnualReport', 'isAudited', 'values'],
        'nestedFields': ['[]', '[].id', '[].symbol', '[].iconUrl', '[].fiscalYear', '[].quarter', '[].isAnnualReport', '[].isAudited', '[].values', '[].values[]', '[].values[].key', '[].values[].value', '[].values[].valueString'],
    },
    'fundamental-selected-quarters-by-id': {
        'topFields': [],
        'fields': ['id', 'symbol', 'iconUrl', 'fiscalYear', 'quarter', 'isAnnualReport', 'isAudited', 'values'],
        'nestedFields': ['[]', '[].id', '[].symbol', '[].iconUrl', '[].fiscalYear', '[].quarter', '[].isAnnualReport', '[].isAudited', '[].values', '[].values[]', '[].values[].key', '[].values[].value', '[].values[].valueString'],
    },
    'fundamental-values': {
        'topFields': [],
        'fields': ['id', 'symbol', 'iconUrl', 'fiscalYear', 'quarter', 'isAnnualReport', 'isAudited', 'values'],
        'nestedFields': ['[]', '[].id', '[].symbol', '[].iconUrl', '[].fiscalYear', '[].quarter', '[].isAnnualReport', '[].isAudited', '[].values', '[].values[]', '[].values[].key', '[].values[].value', '[].values[].valueString'],
    },
    'high-low-52w': {
        'topFields': [],
        'fields': ['date', 'symbol', 'name', 'logo', 'fiftyTwoWeekHigh', 'fiftyTwoWeekLow', 'lastTradedPrice', 'previousClose', 'change', 'changePercentage'],
        'nestedFields': ['[]', '[].date', '[].symbol', '[].name', '[].logo', '[].fiftyTwoWeekHigh', '[].fiftyTwoWeekLow', '[].lastTradedPrice', '[].previousClose', '[].change', '[].changePercentage'],
    },
    'holiday-today': {
        'topFields': ['isHoliday', 'description'],
        'fields': ['isHoliday', 'description'],
        'nestedFields': ['isHoliday', 'description'],
    },
    'holidays': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['id', 'date', 'description', 'isActive'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].id', 'content[].date', 'content[].description', 'content[].isActive', 'hasPrevious', 'hasNext'],
    },
    'home-page-data': {
        'topFields': ['marketStatus', 'marketSummary', 'stockSummary', 'indices', 'subIndices', 'topGainers', 'topLosers', 'topTurnover', 'topTradedShares', 'topTransactions', 'demand', 'supply', 'liveCompanyData'],
        'fields': ['iconUrl', 'change', 'sector', 'totalTransactions', 'securityId', 'securityName', 'symbol', 'indexId', 'openPrice', 'highPrice', 'lowPrice', 'totalTradeQuantity', 'totalTradeValue', 'lastTradedPrice', 'percentageChange', 'lastUpdatedDateTime', 'lastTradedVolume', 'previousClose'],
        'nestedFields': ['marketStatus', 'marketStatus.status', 'marketStatus.time', 'marketSummary', 'marketSummary[]', 'marketSummary[].name', 'marketSummary[].value', 'stockSummary', 'stockSummary.advanced', 'stockSummary.declined', 'stockSummary.unchanged', 'stockSummary.positiveCircuit', 'stockSummary.negativeCircuit', 'indices', 'indices[]', 'indices[].name', 'indices[].symbol', 'indices[].currentValue', 'indices[].change', 'indices[].changePercent', 'indices[].sector', 'subIndices', 'subIndices[]', 'subIndices[].name', 'subIndices[].symbol', 'subIndices[].currentValue', 'subIndices[].change', 'subIndices[].changePercent', 'subIndices[].sector', 'topGainers', 'topGainers[]', 'topGainers[].symbol', 'topGainers[].name', 'topGainers[].icon', 'topGainers[].lastTradedPrice', 'topGainers[].change', 'topGainers[].changePercent', 'topLosers', 'topLosers[]', 'topLosers[].symbol', 'topLosers[].name', 'topLosers[].icon', 'topLosers[].lastTradedPrice', 'topLosers[].change', 'topLosers[].changePercent', 'topTurnover', 'topTurnover[]', 'topTurnover[].symbol', 'topTurnover[].name', 'topTurnover[].icon', 'topTurnover[].turnover', 'topTurnover[].lastTradedPrice', 'topTurnover[].change', 'topTurnover[].changePercent', 'topTradedShares', 'topTradedShares[]', 'topTradedShares[].symbol', 'topTradedShares[].name', 'topTradedShares[].icon', 'topTradedShares[].sharesTraded', 'topTradedShares[].lastTradedPrice', 'topTradedShares[].change', 'topTradedShares[].changePercent', 'topTransactions', 'topTransactions[]', 'topTransactions[].symbol', 'topTransactions[].name', 'topTransactions[].icon', 'topTransactions[].transactions', 'topTransactions[].lastTradedPrice', 'topTransactions[].change', 'topTransactions[].changePercent', 'demand', 'supply', 'liveCompanyData', 'liveCompanyData[]', 'liveCompanyData[].iconUrl', 'liveCompanyData[].change', 'liveCompanyData[].sector', 'liveCompanyData[].totalTransactions', 'liveCompanyData[].securityId', 'liveCompanyData[].securityName', 'liveCompanyData[].symbol', 'liveCompanyData[].indexId', 'liveCompanyData[].openPrice', 'liveCompanyData[].highPrice', 'liveCompanyData[].lowPrice', 'liveCompanyData[].totalTradeQuantity', 'liveCompanyData[].totalTradeValue', 'liveCompanyData[].lastTradedPrice', 'liveCompanyData[].percentageChange', 'liveCompanyData[].lastUpdatedDateTime', 'liveCompanyData[].lastTradedVolume', 'liveCompanyData[].previousClose'],
    },
    'index-datewise': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['date', 'open', 'high', 'low', 'close', 'volume', 'transactions', 'turnover', 'changePercent', 'change', 'fiftyTwoWeekHigh', 'fiftyTwoWeekLow'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].date', 'content[].open', 'content[].high', 'content[].low', 'content[].close', 'content[].volume', 'content[].transactions', 'content[].turnover', 'content[].changePercent', 'content[].change', 'content[].fiftyTwoWeekHigh', 'content[].fiftyTwoWeekLow', 'hasPrevious', 'hasNext'],
    },
    'index-list': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['id', 'nepseIndexId', 'symbol', 'tmsSymbol', 'name', 'isSubIndex'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].id', 'content[].nepseIndexId', 'content[].symbol', 'content[].tmsSymbol', 'content[].name', 'content[].isSubIndex', 'hasPrevious', 'hasNext'],
    },
    'intraday-graph': {
        'topFields': [],
        'fields': ['contractQuantity', 'contractRate', 'time'],
        'nestedFields': ['[]', '[].contractQuantity', '[].contractRate', '[].time'],
    },
    'margin-trade': {
        'topFields': ['range', 'fromDate', 'toDate', 'latestDate', 'earliestDate', 'days', 'companies', 'totalQuantity', 'totalAmount', 'daily', 'items', 'sectors'],
        'fields': ['symbol', 'securityName', 'securityId', 'iconUrl', 'sectorId', 'sectorName', 'shareType', 'quantity', 'amount', 'avgPrice', 'days', 'share', 'lastDate'],
        'nestedFields': ['range', 'fromDate', 'toDate', 'latestDate', 'earliestDate', 'days', 'companies', 'totalQuantity', 'totalAmount', 'daily', 'daily[]', 'daily[].date', 'daily[].quantity', 'daily[].amount', 'daily[].companies', 'items', 'items[]', 'items[].symbol', 'items[].securityName', 'items[].securityId', 'items[].iconUrl', 'items[].sectorId', 'items[].sectorName', 'items[].shareType', 'items[].quantity', 'items[].amount', 'items[].avgPrice', 'items[].days', 'items[].share', 'items[].lastDate', 'sectors', 'sectors[]', 'sectors[].sectorId', 'sectors[].sectorName', 'sectors[].companies', 'sectors[].quantity', 'sectors[].amount', 'sectors[].share', 'sectors[].topSymbol'],
    },
    'market-depth': {
        'topFields': ['totalBuyQty', 'marketDepth', 'totalSellQty'],
        'fields': ['totalBuyQty', 'marketDepth', 'totalSellQty'],
        'nestedFields': ['totalBuyQty', 'marketDepth', 'marketDepth.buyMarketDepthList', 'marketDepth.sellMarketDepthList', 'totalSellQty'],
    },
    'market-status': {
        'topFields': ['isOpen', 'asOf', 'id'],
        'fields': ['isOpen', 'asOf', 'id'],
        'nestedFields': ['isOpen', 'asOf', 'id'],
    },
    'mini-screener': {
        'topFields': [],
        'fields': ['id', 'symbol', 'name', 'nepseSecurityId', 'ltp', 'previousClose', 'open', 'high', 'low', 'change', 'volume', 'turnover', 'transactions', 'changePercent', 'lastUpdatedTime', 'iconUrl', 'sector', 'sectorId', 'isPromoter', 'activeStatus', 'totalSharePercent', 'floatSharePercent', 'group', 'instrumentType', 'listedShares', 'publicShares', 'promoterShares', 'marketCap', 'floatCap', 'paidUpCapital', 'faceValue', 'fiftyTwoWeekHigh', 'fiftyTwoWeekLow', 'eps', 'peRatio', 'bookValue', 'pricePerBookValue', 'oneYearYield', 'fiscalYear', 'netProfit', 'fundamentalPeriod'],
        'nestedFields': ['[]', '[].id', '[].symbol', '[].name', '[].nepseSecurityId', '[].ltp', '[].previousClose', '[].open', '[].high', '[].low', '[].change', '[].volume', '[].turnover', '[].transactions', '[].changePercent', '[].lastUpdatedTime', '[].iconUrl', '[].sector', '[].sectorId', '[].isPromoter', '[].activeStatus', '[].totalSharePercent', '[].floatSharePercent', '[].group', '[].instrumentType', '[].listedShares', '[].publicShares', '[].promoterShares', '[].marketCap', '[].floatCap', '[].paidUpCapital', '[].faceValue', '[].fiftyTwoWeekHigh', '[].fiftyTwoWeekLow', '[].eps', '[].peRatio', '[].bookValue', '[].pricePerBookValue', '[].oneYearYield', '[].fiscalYear', '[].netProfit', '[].fundamentalPeriod'],
    },
    'price-history': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['symbol', 'id', 'iconUrl', 'averageTradedPrice', 'transactions', 'turnover', 'fiftyTwoWeekHigh', 'fiftyTwoWeekLow', 'date', 'open', 'high', 'low', 'close', 'volume', 'changePercent', 'change'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].symbol', 'content[].id', 'content[].iconUrl', 'content[].averageTradedPrice', 'content[].transactions', 'content[].turnover', 'content[].fiftyTwoWeekHigh', 'content[].fiftyTwoWeekLow', 'content[].date', 'content[].open', 'content[].high', 'content[].low', 'content[].close', 'content[].volume', 'content[].changePercent', 'content[].change', 'hasPrevious', 'hasNext'],
    },
    'price-history-change-summary': {
        'topFields': [],
        'fields': ['name', 'change', 'changeAdj', 'changePercent', 'changePercentAdj', 'date'],
        'nestedFields': ['[]', '[].name', '[].change', '[].changeAdj', '[].changePercent', '[].changePercentAdj', '[].date'],
    },
    'public-offerings': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['id', 'slug', 'securityId', 'symbol', 'name', 'iconUrl', 'sector', 'units', 'price', 'priceUpto', 'cutOffPrice', 'totalAmount', 'openingDate', 'closingDate', 'extendedClosingDate', 'resultPublishedDate', 'listingDate', 'bookClosureDate', 'issueManager', 'remarks', 'rightShareRatio', 'prospectus', 'newsUrl', 'ratingData', 'type', 'for', 'isActive', 'isSebonApproved', 'status'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].id', 'content[].slug', 'content[].securityId', 'content[].symbol', 'content[].name', 'content[].iconUrl', 'content[].sector', 'content[].units', 'content[].price', 'content[].priceUpto', 'content[].cutOffPrice', 'content[].totalAmount', 'content[].openingDate', 'content[].closingDate', 'content[].extendedClosingDate', 'content[].resultPublishedDate', 'content[].listingDate', 'content[].bookClosureDate', 'content[].issueManager', 'content[].remarks', 'content[].rightShareRatio', 'content[].prospectus', 'content[].newsUrl', 'content[].ratingData', 'content[].type', 'content[].for', 'content[].isActive', 'content[].isSebonApproved', 'content[].status', 'hasPrevious', 'hasNext'],
    },
    'rate-trade-breakdown': {
        'topFields': [],
        'fields': ['rate', 'quantity', 'quantityPercentage', 'amount', 'amountPercentage', 'transactions', 'transactionsPercentage'],
        'nestedFields': ['[]', '[].rate', '[].quantity', '[].quantityPercentage', '[].amount', '[].amountPercentage', '[].transactions', '[].transactionsPercentage'],
    },
    'security-peers': {
        'topFields': [],
        'fields': ['symbol', 'name', 'iconUrl', 'marketCap', 'ltp', 'change', 'changePercent', 'priceDifference', 'marketCapDifference'],
        'nestedFields': ['[]', '[].symbol', '[].name', '[].iconUrl', '[].marketCap', '[].ltp', '[].change', '[].changePercent', '[].priceDifference', '[].marketCapDifference'],
    },
    'stock-actions': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['id', 'symbol', 'securityName', 'securityIconUrl', 'code', 'title', 'description', 'category', 'severity', 'badgeType', 'iconUrl', 'darkIconUrl', 'sessionDate', 'createdDate', 'timeAgo'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].id', 'content[].symbol', 'content[].securityName', 'content[].securityIconUrl', 'content[].code', 'content[].title', 'content[].description', 'content[].category', 'content[].severity', 'content[].badgeType', 'content[].iconUrl', 'content[].darkIconUrl', 'content[].sessionDate', 'content[].createdDate', 'content[].timeAgo', 'hasPrevious', 'hasNext'],
    },
    'stock-actions-codes': {
        'topFields': [],
        'fields': ['code', 'name', 'category'],
        'nestedFields': ['[]', '[].code', '[].name', '[].category'],
    },
    'stock-actions-summary': {
        'topFields': ['sessionDate', 'symbol', 'totalActions', 'uniqueSymbols', 'bullish', 'bearish', 'warning', 'neutral', 'sentiment', 'sentimentScore', 'bySeverity', 'byCategory', 'topSymbols', 'topActions'],
        'fields': ['sessionDate', 'symbol', 'totalActions', 'uniqueSymbols', 'bullish', 'bearish', 'warning', 'neutral', 'sentiment', 'sentimentScore', 'bySeverity', 'byCategory', 'topSymbols', 'topActions'],
        'nestedFields': ['sessionDate', 'symbol', 'totalActions', 'uniqueSymbols', 'bullish', 'bearish', 'warning', 'neutral', 'sentiment', 'sentimentScore', 'bySeverity', 'bySeverity.major', 'bySeverity.notable', 'bySeverity.info', 'byCategory', 'byCategory.price', 'byCategory.volume', 'byCategory.technicalAnalysis', 'topSymbols', 'topSymbols[]', 'topSymbols[].symbol', 'topSymbols[].securityName', 'topSymbols[].securityIconUrl', 'topSymbols[].count', 'topSymbols[].bullish', 'topSymbols[].bearish', 'topActions', 'topActions[]', 'topActions[].code', 'topActions[].name', 'topActions[].category', 'topActions[].count'],
    },
    'stock-news': {
        'topFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'hasPrevious', 'hasNext'],
        'fields': ['id', 'title', 'summary', 'imageUrl', 'publishedDate', 'timeAgo', 'stockSymbols', 'language'],
        'nestedFields': ['pageIndex', 'totalPages', 'totalItems', 'pageSize', 'content', 'content[]', 'content[].id', 'content[].title', 'content[].summary', 'content[].imageUrl', 'content[].publishedDate', 'content[].timeAgo', 'content[].stockSymbols', 'content[].language', 'content[].stockSymbols[]', 'hasPrevious', 'hasNext'],
    },
    'technical-ratings': {
        'topFields': ['content', 'date', 'iconUrl', 'name', 'symbol'],
        'fields': ['content', 'date', 'iconUrl', 'name', 'symbol'],
        'nestedFields': ['content', 'content.movingAverages', 'content.movingAverages.averages', 'content.movingAverages.averages[]', 'content.movingAverages.averages[].action', 'content.movingAverages.averages[].name', 'content.movingAverages.averages[].value', 'content.movingAverages.summary', 'content.movingAverages.summary.buy', 'content.movingAverages.summary.neutral', 'content.movingAverages.summary.sell', 'content.movingAverages.summary.total', 'content.oscillatorRating', 'content.oscillatorRating.ratings', 'content.oscillatorRating.ratings[]', 'content.oscillatorRating.ratings[].action', 'content.oscillatorRating.ratings[].name', 'content.oscillatorRating.ratings[].value', 'content.oscillatorRating.summary', 'content.oscillatorRating.summary.buy', 'content.oscillatorRating.summary.neutral', 'content.oscillatorRating.summary.sell', 'content.oscillatorRating.summary.total', 'date', 'iconUrl', 'name', 'symbol'],
    },
    'todays-price': {
        'topFields': ['content', 'pageable', 'totalPages', 'totalElements', 'last', 'number', 'size', 'numberOfElements', 'sort', 'first', 'empty'],
        'fields': ['businessDate', 'securityId', 'symbol', 'securityName', 'openPrice', 'highPrice', 'lowPrice', 'closePrice', 'totalTradedQuantity', 'totalTradedValue', 'previousDayClosePrice', 'fiftyTwoWeekHigh', 'fiftyTwoWeekLow', 'lastUpdatedTime', 'lastUpdatedPrice', 'totalTrades', 'averageTradedPrice', 'marketCapitalization'],
        'nestedFields': ['content', 'content[]', 'content[].businessDate', 'content[].securityId', 'content[].symbol', 'content[].securityName', 'content[].openPrice', 'content[].highPrice', 'content[].lowPrice', 'content[].closePrice', 'content[].totalTradedQuantity', 'content[].totalTradedValue', 'content[].previousDayClosePrice', 'content[].fiftyTwoWeekHigh', 'content[].fiftyTwoWeekLow', 'content[].lastUpdatedTime', 'content[].lastUpdatedPrice', 'content[].totalTrades', 'content[].averageTradedPrice', 'content[].marketCapitalization', 'pageable', 'pageable.sort', 'pageable.sort.sorted', 'pageable.sort.unsorted', 'pageable.sort.empty', 'pageable.pageSize', 'pageable.pageNumber', 'pageable.offset', 'pageable.paged', 'pageable.unpaged', 'totalPages', 'totalElements', 'last', 'number', 'size', 'numberOfElements', 'sort', 'sort.sorted', 'sort.unsorted', 'sort.empty', 'first', 'empty'],
    },
    'top-gainers-losers': {
        'topFields': ['content', 'date', 'info', 'infoUrl'],
        'fields': ['symbol', 'name', 'iconUrl', 'pointChange', 'percentChange', 'lastTradedPrice', 'sector', 'lastUpdatedTime', 'previousUpdatedTime'],
        'nestedFields': ['content', 'content[]', 'content[].symbol', 'content[].name', 'content[].iconUrl', 'content[].pointChange', 'content[].percentChange', 'content[].lastTradedPrice', 'content[].sector', 'content[].lastUpdatedTime', 'content[].previousUpdatedTime', 'date', 'info', 'infoUrl'],
    },
    'unusual-trades': {
        'topFields': ['content', 'date', 'info', 'infoUrl'],
        'fields': ['symbol', 'iconUrl', 'change', 'changePercent', 'buyerBrokerId', 'buyerBrokerName', 'sellerBrokerId', 'sellerBrokerName', 'contractId', 'priceFrom', 'priceTo', 'tradedTime', 'volume', 'turnover'],
        'nestedFields': ['content', 'content[]', 'content[].symbol', 'content[].iconUrl', 'content[].change', 'content[].changePercent', 'content[].buyerBrokerId', 'content[].buyerBrokerName', 'content[].sellerBrokerId', 'content[].sellerBrokerName', 'content[].contractId', 'content[].priceFrom', 'content[].priceTo', 'content[].tradedTime', 'content[].volume', 'content[].turnover', 'date', 'info', 'infoUrl'],
    },
}
