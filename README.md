# ⚽ Sân Bóng Manager

> **Backend API Reference & Performance Optimization Report**
> Python · Go · Node.js · Microservice Architecture

Hệ thống quản lý và cho thuê sân bóng theo giờ, xây dựng theo kiến trúc microservice với FastAPI. Tài liệu này bao gồm toàn bộ API endpoints, tech stack từng service và lộ trình tối ưu hiệu năng với Go/Node.js.

---

## Mục lục

- [Tổng quan kiến trúc](#i-tổng-quan-kiến-trúc)
- [So sánh công nghệ Backend](#ii-so-sánh-công-nghệ-backend)
- [Chi tiết từng Service](#iii-chi-tiết-từng-service)
  - [User Service](#1-user-service--port-8001)
  - [Field Service](#2-field-service--port-8002)
  - [Booking Service](#3-booking-service--port-8003)
  - [Payment Service](#4-payment-service--port-8004)
  - [Notification Service](#5-notification-service--port-8005)
  - [Analytics Service](#6-analytics-service--port-8006)
- [Async Events (RabbitMQ)](#iv-async-events-rabbitmq)
- [Lộ trình triển khai](#v-lộ-trình-triển-khai)

---

## I. Tổng quan kiến trúc

Hệ thống được xây dựng theo kiến trúc microservice với **6 service độc lập**, giao tiếp qua REST API (đồng bộ) và RabbitMQ message broker (bất đồng bộ). Mỗi service có database riêng (**Database-per-Service pattern**) đảm bảo loose coupling và khả năng scale độc lập.

```
┌─────────────────────────────────────────────────────────┐
│                     Client Layer                        │
│              Web App / Mobile / Admin UI                │
└────────────────────┬────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────┐
│               API Gateway (Kong)                        │
│        JWT Auth · Rate Limit · Routing · CORS           │
└──┬──────────┬──────────┬──────────┬──────────┬──────────┘
   │          │          │          │          │
:8001      :8002      :8003      :8004      :8005/:8006
User       Field     Booking   Payment   Notif/Analytics
Service   Service    Service   Service     Service
   │          │          │          │          │
   └──────────┴──────────┴──────────┴──────────┘
                          │
              ┌───────────▼───────────┐
              │    Message Broker     │
              │       RabbitMQ        │
              └───────────────────────┘
```

### Các service trong hệ thống

| Service | Port | Ngôn ngữ | Vai trò |
|---|---|---|---|
| User Service | `:8001` | Python (FastAPI) | Xác thực, phân quyền, quản lý profile |
| Field Service | `:8002` | Python (FastAPI) | Sân bóng, time-slot, tìm kiếm địa lý, đánh giá |
| Booking Service | `:8003` | **Go (Gin)** ← đề xuất | Đặt sân, distributed lock, quản lý trạng thái |
| Payment Service | `:8004` | Python (FastAPI) | Thanh toán đa cổng, webhook, hoàn tiền |
| Notification Service | `:8005` | **Node.js (Fastify)** ← đề xuất | Email, SMS, Push notification (event-driven) |
| Analytics Service | `:8006` | Python (FastAPI) | Báo cáo, dashboard, tỷ lệ lấp đầy |

### Nguyên tắc thiết kế

- **API Gateway (Kong)** — điểm vào duy nhất: auth, rate limit, routing
- **JWT stateless auth** — mỗi service tự verify token, không gọi lại User Service
- **Async I/O toàn bộ** — FastAPI + asyncpg, không có blocking call
- **Event-driven cho side effects** — booking confirm → RabbitMQ → notification gửi email
- **Redis distributed lock** — tránh race condition khi nhiều user đặt cùng slot

---

## II. So sánh công nghệ Backend

| Tiêu chí | Python (FastAPI) | Go (Gin) | Node.js (Fastify) | Khi nào chọn? |
|---|---|---|---|---|
| Concurrency model | Async/await (I/O only), GIL giới hạn CPU | Goroutine (~2KB), không có GIL | Event loop, single-threaded I/O | Go khi cần nhiều goroutine song song |
| Throughput (req/s) | ~30k (async) | ~150k | ~80k | Go cho high-concurrency service |
| Memory footprint | ~50MB / instance | ~10MB / instance | ~25MB / instance | Go cho K8s — pack nhiều pod hơn |
| Startup time | ~1-2 giây | ~50ms | ~200ms | Go/Node cho K8s scale-to-zero |
| Ecosystem data/ML | Tốt nhất (Pandas, NumPy) | Yếu | Trung bình | Python cho Analytics Service |
| Type safety | Pydantic (runtime) | Compile-time (mạnh) | TypeScript (tuỳ chọn) | Go cho Booking Service quan trọng |
| Developer speed | Nhanh nhất | Vừa phải | Nhanh | Python cho MVP và prototyping |
| Docker image size | ~200MB | ~15MB (scratch) | ~120MB | Go cho microservice nhỏ gọn |

### Kết luận lựa chọn công nghệ

- **Python (FastAPI):** giữ cho User, Field, Payment, Analytics — I/O bound, business logic phức tạp, team quen thuộc
- **Go (Gin):** rewrite Booking Service — concurrency cao, goroutine nhẹ, không GIL, throughput gấp 5x
- **Node.js (Fastify):** rewrite Notification Service — event-driven I/O, ecosystem email/SMS/FCM phong phú
- Không rewrite tất cả cùng lúc — **profile bottleneck trước**, rewrite theo thứ tự ưu tiên

---

## III. Chi tiết từng Service

---

### 1. User Service · Port `8001`

Quản lý vòng đời tài khoản người dùng: đăng ký, xác thực, phân quyền, quản lý profile và kiểm soát quyền truy cập theo role (`customer`, `field_owner`, `admin`).

#### Tech Stack

| | |
|---|---|
| **Current Stack** | `FastAPI` + `PostgreSQL` + `Redis` + `JWT (python-jose)` + `bcrypt` |
| **Đề xuất** | ✅ **Giữ nguyên Python/FastAPI** — I/O-bound service, async đã đủ mạnh |
| **Lý do** | User Service chủ yếu là CRUD và xác thực — I/O bound, async FastAPI với asyncpg pool đã đủ mạnh. Không cần rewrite. |

#### Tối ưu hoá hiệu năng

- Redis cache profile user (TTL 5 phút) — tránh query DB mỗi request
- `asyncpg` connection pool (`pool_size=20`) thay vì `psycopg2` sync
- JWT verify bằng `PyJWT` native C extension — nhanh hơn `python-jose` 3x
- Rate limit endpoint `/auth/login` bằng Redis (max 5 lần/phút/IP)
- Celery task gửi email xác nhận bất đồng bộ, không block response

#### API Endpoints

| Method | Auth | Endpoint | Request Body / Params | Response |
|---|---|---|---|---|
| `POST` | Public | `/api/v1/auth/register` | `email, password, full_name, phone, role` | `user_id, email, role, created_at` |
| `POST` | Public | `/api/v1/auth/login` | `email, password` | `access_token, refresh_token, expires_in` |
| `POST` | Public | `/api/v1/auth/refresh` | `refresh_token` | `access_token, expires_in` |
| `POST` | JWT | `/api/v1/auth/logout` | `refresh_token` | `message` |
| `POST` | Public | `/api/v1/auth/forgot-password` | `email` | `message` |
| `POST` | Public | `/api/v1/auth/reset-password` | `token, new_password` | `message` |
| `GET` | JWT | `/api/v1/users/me` | — | `user_id, email, full_name, phone, role, avatar_url` |
| `PUT` | JWT | `/api/v1/users/me` | `full_name?, phone?, avatar_url?` | `user_id, updated_at` |
| `PUT` | JWT | `/api/v1/users/me/password` | `old_password, new_password` | `message` |
| `GET` | JWT | `/api/v1/admin/users` | `[?role, ?search, ?page, ?limit]` | `items[], total, page, limit` |
| `PUT` | JWT | `/api/v1/admin/users/:id/status` | `is_active, reason?` | `user_id, is_active` |

---

### 2. Field Service · Port `8002`

Quản lý thông tin sân bóng, time-slot, giá theo khung giờ, upload ảnh và tìm kiếm theo địa lý. Là service có **lượng đọc cao nhất** trong toàn hệ thống (tỉ lệ read/write = 9:1).

#### Tech Stack

| | |
|---|---|
| **Current Stack** | `FastAPI` + `PostgreSQL` + `Redis` + `Elasticsearch` + `MinIO/S3` |
| **Đề xuất** | ✅ **Giữ nguyên Python/FastAPI** — tối ưu tầng cache và search |
| **Lý do** | Workload read-heavy. Đầu tư vào Redis cache layer và Elasticsearch tìm kiếm địa lý mang lại ROI cao hơn rewrite. |

#### Tối ưu hoá hiệu năng

- Redis cache chi tiết sân (TTL 10 phút), availability theo ngày (TTL 1 phút)
- Elasticsearch `geo_distance` query cho tìm kiếm sân theo bán kính km
- PostgreSQL read replica — query `SELECT` đọc từ replica, ghi vào primary
- MinIO presigned URL cho ảnh — client upload trực tiếp, không qua service
- `asyncpg` pool với statement cache — tránh prepare query mỗi request
- N+1 query elimination với SQLAlchemy `selectinload`

#### API Endpoints

| Method | Auth | Endpoint | Request Body / Params | Response |
|---|---|---|---|---|
| `GET` | Public | `/api/v1/fields` | `[?district, ?type, ?date, ?min_price, ?max_price, ?lat, ?lng, ?radius_km]` | `items[], total, page` |
| `GET` | Public | `/api/v1/fields/:id` | — | `field_id, name, address, images[], slots[], avg_rating` |
| `POST` | JWT | `/api/v1/fields` | `name, address, district, type, description, amenities[]` | `field_id, status: pending` |
| `PUT` | JWT | `/api/v1/fields/:id` | `name?, description?, amenities[]?` | `field_id, updated_at` |
| `DELETE` | JWT | `/api/v1/fields/:id` | — | `message` |
| `POST` | JWT | `/api/v1/fields/:id/images` | `images: File[] (max 10)` | `uploaded[{url, key}]` |
| `DELETE` | JWT | `/api/v1/fields/:id/images/:key` | — | `message` |
| `GET` | Public | `/api/v1/fields/:id/slots` | `[?date]` | `slots[{slot_id, start_time, end_time, price_weekday, price_weekend, status}]` |
| `POST` | JWT | `/api/v1/fields/:id/slots` | `start_time HH:MM, end_time, price_weekday, price_weekend` | `slot_id` |
| `PUT` | JWT | `/api/v1/fields/:id/slots/:slot_id` | `price_weekday?, price_weekend?` | `slot_id, updated_at` |
| `DELETE` | JWT | `/api/v1/fields/:id/slots/:slot_id` | — | `message` |
| `GET` | Public | `/api/v1/fields/:id/availability` | `[?from, ?to]` | `week[{date, slots[{slot_id, status}]}]` |
| `GET` | Public | `/api/v1/fields/:id/reviews` | `[?page]` | `items[], avg_rating, total` |
| `POST` | JWT | `/api/v1/fields/:id/reviews` | `booking_id, rating 1-5, comment?` | `review_id` |
| `PUT` | JWT | `/api/v1/admin/fields/:id/approve` | `status active\|rejected, reason?` | `field_id, status` |

---

### 3. Booking Service · Port `8003`

Xử lý toàn bộ vòng đời đặt sân: tạo booking, lock slot tạm thời, xác nhận thanh toán, hủy và quản lý trạng thái. Đây là service **quan trọng nhất** và có yêu cầu concurrency cao nhất.

#### Trạng thái booking

```
PENDING ──► CONFIRMED ──► COMPLETED
   │              │
   ▼              ▼
EXPIRED      CANCELLED
```

#### Tech Stack

| | |
|---|---|
| **Current Stack** | `FastAPI` + `PostgreSQL` + `Redis (Distributed Lock)` + `RabbitMQ` |
| **Đề xuất** | 🔄 **REWRITE SANG GO (Gin framework)** |
| **Lý do** | Booking Service concurrency-heavy: nhiều goroutine xử lý lock slot đồng thời. Go xử lý 10,000+ concurrent requests với goroutine (~2KB stack) so với thread Python (~8MB). Gin framework cho throughput gấp 5-10x. |

#### Tối ưu hoá hiệu năng

- **Go + Gin framework:** goroutine-based concurrency, không có GIL
- **Redis `SET NX PX`** cho distributed lock — atomic, TTL tự động giải phóng
- **GORM** với `pgx` driver: connection pool native, không overhead
- **Saga pattern** cho distributed transaction với Payment Service
- RabbitMQ dead letter queue: retry tự động khi service downstream fail
- Idempotency key cho mọi POST endpoint — tránh double booking

#### Distributed Lock (core logic)

```go
// booking-service/internal/service/booking.go
func (s *BookingService) CreateBooking(ctx context.Context, req CreateBookingRequest) (*Booking, error) {
    lockKey := fmt.Sprintf("slot_lock:%s:%s", req.SlotID, req.Date)

    // SET NX PX — set nếu chưa tồn tại, TTL 10 phút
    ok, err := s.redis.SetNX(ctx, lockKey, req.UserID, 10*time.Minute).Result()
    if err != nil || !ok {
        return nil, ErrSlotAlreadyLocked
    }

    defer func() {
        if err != nil {
            s.redis.Del(ctx, lockKey) // giải phóng lock nếu có lỗi
        }
    }()

    // tạo booking PENDING + trả về payment URL
    booking, err := s.repo.Create(ctx, req)
    return booking, err
}
```

#### API Endpoints

| Method | Auth | Endpoint | Request Body / Params | Response |
|---|---|---|---|---|
| `POST` | JWT | `/api/v1/bookings` | `field_id, slot_id, date YYYY-MM-DD, note?` | `booking_id, status: PENDING, payment_deadline, total_price, payment_url` |
| `GET` | JWT | `/api/v1/bookings` | `[?status, ?page, ?limit]` | `items[], total, page` |
| `GET` | JWT | `/api/v1/bookings/:id` | — | `booking_id, field{}, slot{}, date, status, payment{}` |
| `POST` | JWT | `/api/v1/bookings/:id/cancel` | `reason?` | `booking_id, status: CANCELLED, refund_amount` |
| `POST` | Internal | `/api/v1/bookings/:id/confirm` | `payment_id, transaction_id` | `booking_id, status: CONFIRMED` |
| `GET` | JWT | `/api/v1/owner/bookings` | `[?field_id, ?date, ?status]` | `items[], total` |
| `GET` | JWT | `/api/v1/owner/bookings/today` | — | `items[], stats{total, confirmed, revenue_today}` |
| `GET` | JWT | `/api/v1/admin/bookings` | `[?field_id, ?user_id, ?date, ?status]` | `items[], total` |
| `POST` | Public | `/api/v1/bookings/check-slot` | `slot_id, date` | `available bool, locked_by uuid\|null, locked_until datetime\|null` |

---

### 4. Payment Service · Port `8004`

Tích hợp đa cổng thanh toán (VNPay, Momo, Stripe), xử lý webhook idempotent, hoàn tiền và báo cáo tài chính. Yêu cầu **bảo mật cao** và webhook phải **đáng tin cậy**.

#### Tech Stack

| | |
|---|---|
| **Current Stack** | `FastAPI` + `PostgreSQL` + `Redis` |
| **Đề xuất** | ✅ **Giữ nguyên Python/FastAPI** — tăng cường bảo mật |
| **Lý do** | Payment Service là I/O-bound hoàn toàn (gọi API cổng thanh toán, lưu DB). FastAPI async đủ mạnh. Ưu tiên đầu tư vào security hardening và webhook reliability hơn là rewrite. |

#### Tối ưu hoá hiệu năng

- Idempotency key lưu Redis — webhook có thể gọi nhiều lần, chỉ xử lý 1 lần
- HMAC signature verify **trước** khi xử lý bất kỳ webhook nào
- Celery retry queue cho webhook thất bại (max 3 lần, exponential backoff)
- Database transaction + **outbox pattern**: tránh partial update khi crash
- Audit log mọi thay đổi trạng thái payment vào immutable table
- `httpx` async client pool cho request đến VNPay/Momo/Stripe

#### Webhook Idempotency Pattern

```python
# payment-service/app/api/webhooks.py
async def handle_vnpay_webhook(data: VNPayWebhookData, redis: Redis, db: AsyncSession):
    # 1. Verify HMAC signature trước
    if not verify_vnpay_signature(data):
        raise HTTPException(400, "Invalid signature")

    # 2. Idempotency check — chỉ xử lý 1 lần
    idempotency_key = f"webhook:vnpay:{data.vnp_TxnRef}"
    if await redis.exists(idempotency_key):
        return {"RspCode": "00", "Message": "Already processed"}

    # 3. Xử lý trong transaction
    async with db.begin():
        await process_payment(data, db)
        await redis.set(idempotency_key, "1", ex=86400)  # TTL 24h

    return {"RspCode": "00", "Message": "OK"}
```

#### API Endpoints

| Method | Auth | Endpoint | Request Body / Params | Response |
|---|---|---|---|---|
| `POST` | JWT | `/api/v1/payments/create` | `booking_id, gateway vnpay\|momo\|stripe, return_url` | `payment_id, payment_url, expires_at` |
| `GET` | JWT | `/api/v1/payments/:id` | — | `payment_id, booking_id, amount, status, gateway, created_at` |
| `GET` | JWT | `/api/v1/payments/booking/:booking_id` | — | `payment_id, status, amount` |
| `POST` | Public | `/api/v1/payments/webhook/vnpay` | `vnp_TxnRef, vnp_ResponseCode, vnp_SecureHash, ...` | `RspCode: 00, Message: OK` |
| `POST` | Public | `/api/v1/payments/webhook/momo` | `orderId, resultCode, signature, ...` | `message: OK` |
| `POST` | Public | `/api/v1/payments/webhook/stripe` | `Stripe-Signature header, raw body` | `received: true` |
| `POST` | JWT | `/api/v1/payments/:id/refund` | `reason?, amount? (partial refund)` | `refund_id, amount, status: PROCESSING` |
| `GET` | JWT | `/api/v1/owner/revenue` | `[?from, ?to, ?field_id]` | `total, by_day[], by_field[]` |
| `GET` | JWT | `/api/v1/admin/transactions` | `[?gateway, ?status, ?from, ?to]` | `items[], total, total_amount` |

---

### 5. Notification Service · Port `8005`

Consume event từ RabbitMQ và gửi thông báo đa kênh (Email, SMS, Push notification). Service này **event-driven hoàn toàn**, không nhận request trực tiếp từ client.

#### Tech Stack

| | |
|---|---|
| **Current Stack** | `FastAPI` + `RabbitMQ Consumer` + `SendGrid` + `Twilio` + `Firebase FCM` |
| **Đề xuất** | 🔄 **CHUYỂN SANG NODE.JS (Fastify) hoặc Bun.js** |
| **Lý do** | Event-driven I/O thuần túy: đọc queue → gọi API bên thứ 3 → ghi DB. Node.js event loop không có GIL, ecosystem SDK email/SMS/FCM phong phú và battle-tested. Bun.js cho startup nhanh hơn 4x Node khi dùng K8s. |

#### Tối ưu hoá hiệu năng

- **Node.js + Fastify:** nhanh hơn Express 2x, schema validation native
- `amqplib` consumer với `prefetch(10)`: xử lý 10 message song song
- Retry queue với **dead letter exchange**: message fail được retry 3 lần
- Template engine: **Handlebars** cho email HTML, lưu template trong Payload CMS
- **Batch notification**: gom nhiều push gửi 1 lần qua FCM batch API
- **Bull queue** (Redis-backed) cho scheduled reminder trước giờ đặt sân

#### Consumer Pattern (Node.js)

```javascript
// notification-service/src/consumers/booking.consumer.js
const channel = await connection.createChannel();
await channel.assertQueue('booking.confirmed', { durable: true });
channel.prefetch(10); // xử lý tối đa 10 message cùng lúc

channel.consume('booking.confirmed', async (msg) => {
  const event = JSON.parse(msg.content.toString());
  try {
    await Promise.all([
      emailService.sendBookingConfirm(event),
      smsService.sendReminder(event),
      fcmService.pushNotification(event),
    ]);
    channel.ack(msg);
  } catch (err) {
    // nack → đẩy vào dead letter queue để retry
    channel.nack(msg, false, false);
  }
});
```

#### API Endpoints

| Method | Auth | Endpoint | Request Body / Params | Response |
|---|---|---|---|---|
| `POST` | Internal | `/api/v1/notifications/send` | `user_id, type email\|sms\|push, template, data{}` | `notification_id, status: queued` |
| `GET` | JWT | `/api/v1/notifications` | `[?read=false, ?page]` | `items[{id, type, title, read, created_at}], unread_count` |
| `PUT` | JWT | `/api/v1/notifications/:id/read` | — | `notification_id, read: true` |
| `PUT` | JWT | `/api/v1/notifications/read-all` | — | `updated_count` |
| `POST` | JWT | `/api/v1/notifications/fcm-token` | `token, platform ios\|android\|web` | `message: Token registered` |
| `DELETE` | JWT | `/api/v1/notifications/fcm-token` | `token` | `message: Token removed` |

---

### 6. Analytics Service · Port `8006`

Tổng hợp và báo cáo dữ liệu kinh doanh: doanh thu, tỷ lệ lấp đầy, top sân, hành vi người dùng. Service đọc nhiều, tính toán nặng nhưng **không cần real-time tuyệt đối**.

#### Tech Stack

| | |
|---|---|
| **Current Stack** | `FastAPI` + `PostgreSQL` + `Redis` + `Celery` |
| **Đề xuất** | ✅ **Giữ nguyên Python/FastAPI** — tối ưu aggregation query |
| **Lý do** | Python có hệ sinh thái data processing mạnh nhất: Pandas, NumPy, SQLAlchemy core. Analytics là batch processing — không cần ultra-low latency. Python hoàn toàn phù hợp với pre-computed cache. |

#### Tối ưu hoá hiệu năng

- **Celery beat scheduler:** pre-compute báo cáo mỗi 5 phút, lưu Redis
- **PostgreSQL materialized view:** tổng hợp `daily_revenue`, `field_stats`
- `REFRESH MATERIALIZED VIEW CONCURRENTLY` — không lock khi refresh
- **Pandas** cho pivot/aggregate phức tạp trong Celery task
- Redis cache kết quả dashboard (TTL 1 phút) — tránh query nặng real-time
- **TimescaleDB extension:** time-series data cho revenue chart hiệu quả hơn

#### API Endpoints

| Method | Auth | Endpoint | Request Body / Params | Response |
|---|---|---|---|---|
| `GET` | JWT | `/api/v1/analytics/dashboard` | — | `total_users, total_fields, bookings_today, revenue_month, occupancy_rate` |
| `GET` | JWT | `/api/v1/analytics/fields/top` | `[?from, ?to, ?limit=10]` | `items[{field_id, name, total_bookings, revenue}]` |
| `GET` | JWT | `/api/v1/analytics/revenue/summary` | `[?period=week\|month\|year]` | `current_period, previous_period, growth_percent, by_day[]` |
| `GET` | JWT | `/api/v1/analytics/occupancy` | `[?field_id, ?from, ?to]` | `by_hour[{hour, rate}], by_day_of_week[], peak_hours[]` |

---

## IV. Async Events (RabbitMQ)

Các event bất đồng bộ được publish qua RabbitMQ khi trạng thái quan trọng thay đổi. Consumer đăng ký lắng nghe và xử lý side effects **mà không làm chậm response** của service gốc.

| Event | Publisher | Consumer(s) | Payload chính |
|---|---|---|---|
| `BOOKING_CONFIRMED` | Booking Service | Notification Service | `booking_id, user_id, field_name, date, slot_time, total_price` |
| `BOOKING_CANCELLED` | Booking Service | Notification, Payment | `booking_id, user_id, reason, refund_amount` |
| `BOOKING_REMINDER` | Booking Service | Notification Service | `booking_id, user_id, field_name, starts_in_minutes=60` |
| `PAYMENT_SUCCESS` | Payment Service | Booking, Analytics | `payment_id, booking_id, amount, gateway` |
| `PAYMENT_FAILED` | Payment Service | Booking Service | `payment_id, booking_id, reason` |
| `FIELD_APPROVED` | Field Service | Notification Service | `field_id, owner_id, field_name` |
| `USER_REGISTERED` | User Service | Notification Service | `user_id, email, full_name` |

### Event flow: Đặt sân thành công

```
User đặt sân
    │
    ▼
Booking Service ──► Redis lock slot (SET NX PX, TTL 10 phút)
                ──► DB tạo booking PENDING
                ──► Trả về payment_url cho client

User thanh toán qua VNPay/Momo/Stripe
    │
    ▼
Payment Service ──► Verify HMAC webhook signature
                ──► Idempotency check Redis
                ──► Cập nhật payment SUCCESS
                ──► Publish PAYMENT_SUCCESS ──► Booking Service: CONFIRMED
                                           └──► Analytics Service: update stats
    │
    ▼
Booking Service ──► Publish BOOKING_CONFIRMED
    │
    ▼
Notification Service (consume event):
    ├── SendGrid: email xác nhận đặt sân
    ├── Twilio:   SMS nhắc lịch trước 1 giờ (Celery scheduled)
    └── FCM:      push notification lên mobile
```

---

## V. Lộ trình triển khai

Thứ tự ưu tiên thực tế cho fresher Backend Python: build monolith để hiểu domain → tách microservice → tối ưu bottleneck bằng Go/Node → production hardening.

### Phase 1 — Python MVP `(1–2 tháng)`

> Monolith FastAPI · Validate domain logic

- Tất cả service trong 1 FastAPI app duy nhất
- PostgreSQL + Redis + auth cơ bản + booking flow
- Unit test, target coverage > 70%
- Dockerize app

**Kết quả:** App chạy end-to-end, hiểu rõ domain trước khi chia service.

### Phase 2 — Microservice `(1–2 tháng)`

> Tách service · Giao tiếp REST

- Chia thành 6 service độc lập
- Docker Compose chạy tất cả cùng nhau
- RabbitMQ event bus cho async notification
- CI/CD pipeline với GitHub Actions

**Kết quả:** Deploy từng service riêng, CI/CD tự động.

### Phase 3 — Polyglot `(2–3 tháng)`

> Rewrite bottleneck · Go + Node.js

- Booking Service → **Go + Gin** (distributed lock, concurrency)
- Notification Service → **Node.js + Fastify** (event consumer)
- Kubernetes HPA (Horizontal Pod Autoscaler) setup
- Load test với Locust để validate throughput

**Kết quả:** Booking 5–10x throughput, K8s auto-scaling hoạt động.

### Phase 4 — Production Hardening `(1–2 tháng)`

> Observability · Security

- Prometheus + Grafana dashboard monitoring
- Jaeger distributed tracing xuyên service
- Security audit: OWASP checklist, penetration test
- Load test Locust ở production load

**Kết quả:** 99.9% uptime, P95 latency < 200ms.

---

## Tổng kết

| Service | Endpoints | Ngôn ngữ đề xuất | Lý do chính |
|---|---|---|---|
| User Service | 11 | Python (FastAPI) | I/O bound, CRUD, team quen thuộc |
| Field Service | 15 | Python (FastAPI) | Read-heavy, cache layer đủ |
| Booking Service | 9 | **Go (Gin)** | Concurrency cao, goroutine vs GIL |
| Payment Service | 9 | Python (FastAPI) | I/O bound, security focus |
| Notification Service | 6 | **Node.js (Fastify)** | Event-driven I/O, FCM/email ecosystem |
| Analytics Service | 4 | Python (FastAPI) | Pandas/NumPy, batch processing |
| **Tổng** | **54 endpoints** | | |

### Nguyên tắc quan trọng nhất

1. **Đừng premature optimize** — profile trước, rewrite sau khi có data thực tế
2. **Monolith trước, microservice sau** — đừng bắt đầu bằng microservice khi chưa hiểu domain
3. **Bottleneck thực tế** của hầu hết app là database query chậm, không phải ngôn ngữ
4. **Horizontal scaling** (thêm replica) thường rẻ hơn và nhanh hơn rewrite sang Go
5. **Go/Node là investment tốt cho CV** — học song song nhưng không vội rewrite

---

*Sân Bóng Manager — Backend Architecture Report*
*Python · Go · Node.js · Microservice · Redis · PostgreSQL · RabbitMQ · Kong*
