"""Order operations for MetaTrader 5.

Handles order placement, modification, and position closing.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional

import MetaTrader5 as mt5

from src.config import config
from src.mt5.market_data import MarketData


@dataclass
class OrderResult:
    """Result of an order operation."""

    success: bool
    ticket: Optional[int] = None
    volume: float = 0.0
    price: float = 0.0
    error_code: Optional[int] = None
    error_message: str = ""
    comment: str = ""


@dataclass
class Position:
    """Open position information."""

    ticket: int
    symbol: str
    direction: str  # 'buy' or 'sell'
    volume: float
    price_open: float
    price_current: float
    sl: float
    tp: float
    profit: float
    swap: float
    commission: float
    magic: int
    time: datetime
    comment: str


class OrderError(Exception):
    """Custom exception for order errors."""

    pass


class OrderManager:
    """Manage orders and positions in MT5.

    Handles:
    - Market order placement
    - Position modification (SL/TP)
    - Partial and full position closes
    - Position queries
    """

    def __init__(self, magic_number: int = 123456):
        """Initialize order manager.

        Args:
            magic_number: Magic number for identifying bot orders
        """
        self.magic_number = magic_number
        self.market_data = MarketData()
        self.default_symbol = config.trading.symbol if config else "XAUUSD"

    def place_market_order(
        self,
        symbol: str,
        direction: str,
        lot_size: float,
        sl_price: float,
        tp_price: float,
        comment: str = "",
    ) -> OrderResult:
        """Place a market order.

        Args:
            symbol: Trading symbol
            direction: 'buy' or 'sell'
            lot_size: Position size in lots
            sl_price: Stop loss price
            tp_price: Take profit price (TP1)
            comment: Order comment

        Returns:
            OrderResult with execution details.
        """
        # Validate direction
        order_type = mt5.ORDER_TYPE_BUY if direction.lower() == "buy" else mt5.ORDER_TYPE_SELL

        # Get current price
        tick = self.market_data.get_tick(symbol)
        price = tick.ask if direction.lower() == "buy" else tick.bid

        # Build order request
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": lot_size,
            "type": order_type,
            "price": price,
            "sl": sl_price,
            "tp": tp_price,
            "deviation": 20,  # Max slippage in points
            "magic": self.magic_number,
            "comment": comment or "GoldDigger",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        # Send order
        result = mt5.order_send(request)

        if result is None:
            error = mt5.last_error()
            return OrderResult(
                success=False,
                error_code=error[0] if error else None,
                error_message=f"Order send failed: {error}",
            )

        if result.retcode != mt5.TRADE_RETCODE_DONE:
            return OrderResult(
                success=False,
                error_code=result.retcode,
                error_message=f"Order failed: {result.comment}",
            )

        return OrderResult(
            success=True,
            ticket=result.order,
            volume=result.volume,
            price=result.price,
            comment=result.comment,
        )

    def modify_position(
        self,
        ticket: int,
        sl_price: Optional[float] = None,
        tp_price: Optional[float] = None,
    ) -> OrderResult:
        """Modify an existing position's SL/TP.

        Args:
            ticket: Position ticket number
            sl_price: New stop loss price (None to keep current)
            tp_price: New take profit price (None to keep current)

        Returns:
            OrderResult with modification details.
        """
        # Get current position
        position = mt5.positions_get(ticket=ticket)
        if not position:
            return OrderResult(
                success=False,
                error_message=f"Position {ticket} not found",
            )

        pos = position[0]

        # Use current values if not specified
        new_sl = sl_price if sl_price is not None else pos.sl
        new_tp = tp_price if tp_price is not None else pos.tp

        # Build modification request
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": pos.symbol,
            "position": ticket,
            "sl": new_sl,
            "tp": new_tp,
        }

        result = mt5.order_send(request)

        if result is None:
            error = mt5.last_error()
            return OrderResult(
                success=False,
                error_code=error[0] if error else None,
                error_message=f"Modification failed: {error}",
            )

        if result.retcode != mt5.TRADE_RETCODE_DONE:
            return OrderResult(
                success=False,
                error_code=result.retcode,
                error_message=f"Modification failed: {result.comment}",
            )

        return OrderResult(
            success=True,
            ticket=ticket,
            comment="Position modified",
        )

    def close_position(
        self,
        ticket: int,
        lot_size: Optional[float] = None,
        comment: str = "",
    ) -> OrderResult:
        """Close a position (fully or partially).

        Args:
            ticket: Position ticket number
            lot_size: Lots to close (None for full close)
            comment: Close comment

        Returns:
            OrderResult with close details.
        """
        # Get current position
        position = mt5.positions_get(ticket=ticket)
        if not position:
            return OrderResult(
                success=False,
                error_message=f"Position {ticket} not found",
            )

        pos = position[0]

        # Determine close volume
        close_volume = lot_size if lot_size is not None else pos.volume
        close_volume = min(close_volume, pos.volume)  # Can't close more than exists

        # Get current price
        tick = self.market_data.get_tick(pos.symbol)
        close_price = tick.bid if pos.type == mt5.ORDER_TYPE_BUY else tick.ask

        # Opposite order type for closing
        close_type = mt5.ORDER_TYPE_SELL if pos.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY

        # Build close request
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": pos.symbol,
            "volume": close_volume,
            "type": close_type,
            "position": ticket,
            "price": close_price,
            "deviation": 20,
            "magic": self.magic_number,
            "comment": comment or "GoldDigger Close",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        result = mt5.order_send(request)

        if result is None:
            error = mt5.last_error()
            return OrderResult(
                success=False,
                error_code=error[0] if error else None,
                error_message=f"Close failed: {error}",
            )

        if result.retcode != mt5.TRADE_RETCODE_DONE:
            return OrderResult(
                success=False,
                error_code=result.retcode,
                error_message=f"Close failed: {result.comment}",
            )

        return OrderResult(
            success=True,
            ticket=result.order,
            volume=result.volume,
            price=result.price,
            comment=result.comment,
        )

    def close_all_positions(self, symbol: Optional[str] = None) -> list[OrderResult]:
        """Close all open positions.

        Args:
            symbol: Only close positions for this symbol (None for all)

        Returns:
            List of OrderResults for each close operation.
        """
        results = []
        positions = self.get_open_positions(symbol)

        for pos in positions:
            result = self.close_position(pos.ticket, comment="Close All")
            results.append(result)

        return results

    def get_open_positions(self, symbol: Optional[str] = None) -> list[Position]:
        """Get all open positions.

        Args:
            symbol: Filter by symbol (None for all)

        Returns:
            List of Position objects.
        """
        if symbol:
            positions = mt5.positions_get(symbol=symbol)
        else:
            positions = mt5.positions_get()

        if positions is None:
            return []

        result = []
        for pos in positions:
            direction = "buy" if pos.type == mt5.ORDER_TYPE_BUY else "sell"
            result.append(
                Position(
                    ticket=pos.ticket,
                    symbol=pos.symbol,
                    direction=direction,
                    volume=pos.volume,
                    price_open=pos.price_open,
                    price_current=pos.price_current,
                    sl=pos.sl,
                    tp=pos.tp,
                    profit=pos.profit,
                    swap=pos.swap,
                    commission=0.0,  # MT5 doesn't expose commission on position
                    magic=pos.magic,
                    time=datetime.fromtimestamp(pos.time),
                    comment=pos.comment,
                )
            )

        return result

    def get_bot_positions(self, symbol: Optional[str] = None) -> list[Position]:
        """Get positions opened by this bot (matching magic number).

        Args:
            symbol: Filter by symbol (None for all)

        Returns:
            List of Position objects opened by this bot.
        """
        all_positions = self.get_open_positions(symbol)
        return [p for p in all_positions if p.magic == self.magic_number]

    def get_position_by_ticket(self, ticket: int) -> Optional[Position]:
        """Get a specific position by ticket.

        Args:
            ticket: Position ticket number

        Returns:
            Position object or None if not found.
        """
        positions = mt5.positions_get(ticket=ticket)
        if not positions:
            return None

        pos = positions[0]
        direction = "buy" if pos.type == mt5.ORDER_TYPE_BUY else "sell"

        return Position(
            ticket=pos.ticket,
            symbol=pos.symbol,
            direction=direction,
            volume=pos.volume,
            price_open=pos.price_open,
            price_current=pos.price_current,
            sl=pos.sl,
            tp=pos.tp,
            profit=pos.profit,
            swap=pos.swap,
            commission=0.0,
            magic=pos.magic,
            time=datetime.fromtimestamp(pos.time),
            comment=pos.comment,
        )

    def get_history_deals(
        self,
        from_date: datetime,
        to_date: Optional[datetime] = None,
        symbol: Optional[str] = None,
    ) -> list[dict]:
        """Get closed deal history.

        Args:
            from_date: Start date for history
            to_date: End date (default: now)
            symbol: Filter by symbol

        Returns:
            List of deal dictionaries.
        """
        to_date = to_date or datetime.now()

        if symbol:
            deals = mt5.history_deals_get(from_date, to_date, group=f"*{symbol}*")
        else:
            deals = mt5.history_deals_get(from_date, to_date)

        if deals is None:
            return []

        result = []
        for deal in deals:
            result.append({
                "ticket": deal.ticket,
                "order": deal.order,
                "position_id": deal.position_id,
                "symbol": deal.symbol,
                "type": "buy" if deal.type == mt5.DEAL_TYPE_BUY else "sell",
                "volume": deal.volume,
                "price": deal.price,
                "profit": deal.profit,
                "commission": deal.commission,
                "swap": deal.swap,
                "magic": deal.magic,
                "time": datetime.fromtimestamp(deal.time),
                "comment": deal.comment,
            })

        return result
