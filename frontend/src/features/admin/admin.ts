import { createClient, postForm, type ApiPath, type ApiResponse, type ApiResult } from "@/shared/api/client";
import type { Schemas } from "@/shared/api/contract";
import type { ProductField } from "@/features/order/product-fields";
export { fieldKeys } from "@/features/order/product-fields";
export type { ProductField };
/** Рецепт готового видео: вид, модель, способ передать фото, качество и звук. */
export type GenerationRecipe = Schemas["GenerationRecipe"];
/** Рецепт шаблона: выбирается вручную и может быть ещё не полным. */
export type TemplateRecipe = Schemas["TemplateRecipe"];
/** Строка прайса провайдера: единица, вариант (со звуком/без) и качество. */
export type PriceRow = Schemas["PriceRow"];
/** Модель из каталога RouterAI со всеми возможностями и ценами — как её отдаёт провайдер. */
export type VideoModel = Schemas["VideoModel"];
export type VideoModels = Schemas["VideoModelsOut"];

/** Готовое видео: рецепт и ролик запечатаны, меняются только витринные поля. */
export type AdminProduct = Omit<Schemas["ProductAdminOut"], "fields" | "generation"> & {
  fields: ProductField[];
  generation: GenerationRecipe;
};
export type ProductPatch = Schemas["ProductPatch"];

/** Шаблон (templates в API): рецепт, промпт и данные примера до генерации. */
export type Template = Omit<Schemas["TemplateOut"], "fields"> & { fields: ProductField[] };
export type TemplateFields = Partial<
  Pick<Template, "slug" | "title" | "description" | "prompt" | "price_rub" | "sample_inputs">
> & {
  kind?: "video" | "photo";
  model?: string | null;
  image_mode?: "first_frame" | "references" | null;
  resolution?: string | null;
  audio?: boolean | null;
};


/** Генерация шаблона — как в контракте (включая submission_unknown). */
export type StudioRun = Schemas["RunOut"];

export type StudioState = Schemas["StudioOut"];


const ERRORS: Record<string, string> = {
  refund_not_allowed: "Вернуть деньги сейчас нельзя: заказ ещё в работе или не оплачен.",
  refund_unavailable: "Robokassa не ответила. Нажмите ещё раз: второй возврат не создастся.",
  slug_taken: "Такой адрес страницы уже занят.",
  product_not_found: "Видео не найдено.",
  too_big_file: "Фото больше 15 МБ.",
  not_found: "Админка закрыта.",
  bad_credentials: "Неверный логин или пароль.",
  too_many_requests: "Слишком много попыток. Подождите минуту.",
  price_required: "Впишите цену: без неё товар не создать.",
  slug_required: "Впишите адрес страницы (латиница, цифры, дефис).",
  title_required: "Впишите название.",
  description_required: "Впишите описание.",
  prompt_contract_invalid: "Промт не по контракту переменных — ошибка написана под промтом.",
  field_not_editable: "Поля и длительность задаются только переменными в промте.",
  run_in_progress: "По этому шаблону уже идёт генерация. Дождитесь её окончания.",
  run_has_product: "Эту генерацию нельзя удалить: из неё уже собрано видео. Удалите видео.",
  run_request_conflict: "Этот запрос уже использован для другого примера.",
  photo_count_invalid: "Количество фотографий не совпадает с шаблоном.",
  photos_too_many: "Превышен ресурсный предел: 30 фото на запуск.",
  photos_too_large:
    "Нормализованные фотографии занимают больше 30 МБ суммарно.",
  photo_duplicate:
    "Одно фото нельзя использовать в нескольких входах одного ролика.",
  model_text_unsupported: "Для этой модели не подтверждён режим без фото.",
  photo_upload_missing: "Картинка не дошла до хранилища. Попробуйте ещё раз.",
  nalog_auth_expired: "Не удалось войти в «Мой налог»: проверьте ИНН и пароль ЛК ФЛ.",
  nalog_not_configured: "Формирование чеков выключено: укажите в .env NPD_INN и NPD_PASSWORD.",
  nalog_unavailable: "Сервис «Мой налог» сейчас не отвечает.",
  photo_unsupported_format: "Нужен JPEG, PNG или WebP.",
  category_in_use: "Нельзя удалить категорию, пока к ней привязаны товары.",
  category_not_found: "Категория не найдена.",
  user_not_found: "Пользователь не найден.",
  payment_not_found: "Платёж не найден.",
  photo_broken: "Файл повреждён, выберите другой.",
  photo_too_small: "Картинка слишком маленькая.",
  photo_bad_aspect: "Слишком вытянутая картинка.",
  photo_too_many_pixels: "Картинка слишком большая по пикселям.",
  field_key_duplicate: "Два поля с одной подстановкой — переименуйте одно.",
  placeholder_unknown:
    "В промпте есть подстановка {…}, для которой нет поля. Добавьте поле или уберите её.",
  field_not_in_prompt:
    "Поле есть, а его подстановки в промпте нет. Вставьте её в промпт.",
  fields_invalid: "Поля заполнены не до конца: проверьте подписи и варианты.",
  prompt_required: "Впишите промпт.",
  model_catalog_unavailable:
    "Каталог моделей недоступен. Шаблон сохраняется, генерацию повторите позже.",
  video_model_not_found: "Модели больше нет в каталоге. Выберите другую.",
  model_capabilities_unknown:
    "В каталоге не указаны обязательные ограничения модели. Выберите другую.",
  model_duration_invalid: "Модель не поддерживает выбранную длительность.",
  model_resolution_invalid: "Модель не поддерживает выбранное качество.",
  model_aspect_ratio_invalid: "Модель не поддерживает вертикальные видео 9:16.",
  model_first_frame_unsupported:
    "Модель не поддерживает генерацию по первому кадру.",
  model_references_unsupported: "Модель не поддерживает фото-референсы.",
  model_photo_limit_unknown:
    "Провайдер не указал лимит фото для модели. Несколько фото с ней пока нельзя публиковать.",
  model_photo_limit_exceeded:
    "Количество фото превышает возможности выбранного режима модели.",
  placeholder_invalid:
    "Используйте подстановки вида {variable_name}, без пробелов и вложенных скобок.",
  field_required: "Заполните обязательные поля.",
  input_unknown: "Состав полей изменился. Обновите страницу.",
  fields_too_many: "В шаблоне может быть не больше 20 полей.",
  choice_invalid: "Выберите вариант из списка.",
  date_invalid: "Укажите настоящую календарную дату.",
  date_out_of_range: "Дата вне разрешённого диапазона.",
  text_too_short: "Текст короче установленного минимума.",
  text_too_long: "Текст длиннее лимита.",
  text_bad_chars: "В тексте можно только буквы, цифры и знаки препинания.",
  text_contacts: "В тексте ссылка или номер — такое не пропускаем.",
  model_video_unsupported: "Эта модель не принимает видео. Выберите модель с видеовходом или уберите ролик.",
  social_video_failed: "Не получилось сделать файл для соцсетей: пример не читается.",
  carousel_failed: "Не получилось собрать карусель: пример не читается.",
  carousel_photo_only: "Карусель собирается только для фототовара.",
  text_rejected:
    "Фильтр не пропустил текст: мат, оскорбления или команды модели.",
  video_model_not_allowed: "Эта модель не подходит: нет 9:16 или нужных настроек. Выберите другую.",
  example_required: "Загрузите готовое фото или видео для витрины.",
  example_not_an_image: "Для фото-товара нужен файл картинки (JPEG, PNG или WebP).",
  example_not_a_video: "Для видео-товара нужен видеофайл.",
  example_too_large: "Файл больше 200 МБ — возьмите файл поменьше.",
  partner_slug_taken: "Такая ссылка уже есть. Выберите другой адрес.",
  partner_slug_invalid: "Адрес ссылки: латиница, цифры и дефис, до 40 знаков.",
  partner_percent_invalid: "Процент от 0 до 100.",
  partner_name_invalid: "Впишите имя блогера.",
  partner_not_found: "Партнёр не найден.",
  payout_amount_invalid: "Впишите сумму выплаты больше нуля.",
  payout_exceeds_balance: "Выплата больше, чем сейчас к выплате.",
  payout_not_found: "Выплата не найдена.",
  promo_code_invalid: "Код: латиница, цифры и дефис, от 2 до 32 символов.",
  promo_code_taken: "Такой промокод уже есть.",
  promo_price_invalid: "Цена по промокоду должна быть больше нуля.",
};

/** Типизированный клиент админки: путь, тело и ответ — из backend/openapi.json. */
const adminFeedback = {
  messages: ERRORS, offline: "Нет связи с сервером.",
  fallback: (status: number, code?: string) => `Ошибка ${status}${code ? `: ${code}` : ""}`,
};
const adminApi = createClient(adminFeedback);
const NO_STORE: RequestInit = { cache: "no-store" };
export const adminLogin = (login: string, password: string) =>
  adminApi("post", "/api/admin/login", { body: { login, password }, init: NO_STORE });
export const adminLogout = () => adminApi("post", "/api/admin/logout", { init: NO_STORE });
export const adminMe = () => adminApi("get", "/api/admin/me", { init: NO_STORE });
// Готовые видео
export const listProducts = () =>
  adminApi("get", "/api/admin/products", { init: NO_STORE }) as Promise<ApiResult<AdminProduct[]>>;
export const updateProduct = (id: number, changes: ProductPatch) =>
  adminApi("patch", "/api/admin/products/{product_id}", {
    path: { product_id: id }, body: changes, init: NO_STORE,
  }) as Promise<ApiResult<AdminProduct>>;
/** Удаляет видео насовсем; заказы по нему остаются. */
export const deleteProduct = (id: number) =>
  adminApi("delete", "/api/admin/products/{product_id}", { path: { product_id: id }, init: NO_STORE });
/** Новый шаблон в разделе «Шаблоны» с настройками готового видео. */
export const templateFromProduct = (id: number) =>
  adminApi("post", "/api/admin/products/{product_id}/template", {
    path: { product_id: id }, init: NO_STORE,
  }) as Promise<ApiResult<Template>>;

// Пример видео 9:16 с баннером сайта вверху — файл для публикации в соцсетях (только монтаж).
export type SocialVideo = Schemas["SocialVideoOut"];
export const makeSocialVideo = (id: number) =>
  adminApi("post", "/api/admin/products/{product_id}/social", {
    path: { product_id: id }, init: NO_STORE,
  }) as Promise<ApiResult<SocialVideo>>;

export type SocialCarousel = Schemas["CarouselOut"];
export type SocialCarouselSlide = Schemas["CarouselSlideOut"];
export const makeSocialCarousel = (id: number) =>
  adminApi("post", "/api/admin/products/{product_id}/carousel", {
    path: { product_id: id }, init: NO_STORE,
  }) as Promise<ApiResult<SocialCarousel>>;

/** Заказы пользователя: живут отдельно от видео, поэтому видны и после его удаления. */
export type UserOrder = Schemas["UserOrderRow"];
export type AdminGeneration = Schemas["GenerationRow"];
export type AdminGenerationDetail = Schemas["GenerationDetail"];
export const generationVideoUrl = (orderId: string) =>
  `/api/admin/orders/${orderId}/video`;
export const generationPhotoUrl = (orderId: string, position: number) =>
  `/api/admin/orders/${orderId}/photos/${position}`;
export const getGeneration = (orderId: string) =>
  adminApi("get", "/api/admin/orders/{order_id}", {
    path: { order_id: orderId }, init: NO_STORE,
  });
export const userOrders = (userId: string, limit: number, offset: number) =>
  adminApi("get", "/api/admin/users/{user_id}/orders", {
    path: { user_id: userId }, query: { limit, offset }, init: NO_STORE,
  });
export const deleteUser = (userId: string) =>
  adminApi("delete", "/api/admin/users/{user_id}", {
    path: { user_id: userId }, init: NO_STORE,
  });
export const deletePayment = (paymentId: string) =>
  adminApi("delete", "/api/admin/payments/{payment_id}", {
    path: { payment_id: paymentId }, init: NO_STORE,
  });
export const getPayment = (paymentId: string) =>
  adminApi("get", "/api/admin/payments/{payment_id}", {
    path: { payment_id: paymentId }, init: NO_STORE,
  });

export type AdminCategory = Schemas["CategoryOut"];
export type CategoryIn = Schemas["CategoryIn"];
export type CategoryPatch = Schemas["CategoryPatch"];
export const listCategories = () =>
  adminApi("get", "/api/admin/categories", { init: NO_STORE }) as Promise<ApiResult<AdminCategory[]>>;
export const createCategory = (body: CategoryIn) =>
  adminApi("post", "/api/admin/categories", { body, init: NO_STORE }) as Promise<ApiResult<AdminCategory>>;
export const updateCategory = (id: number, body: CategoryPatch) =>
  adminApi("patch", "/api/admin/categories/{category_id}", {
    path: { category_id: id }, body, init: NO_STORE,
  }) as Promise<ApiResult<AdminCategory>>;
export const deleteCategory = (id: number) =>
  adminApi("delete", "/api/admin/categories/{category_id}", {
    path: { category_id: id }, init: NO_STORE,
  });

// Партнёрские ссылки блогеров
export type AdminPartner = Schemas["PartnerRow"];
export type PartnerCreate = Schemas["PartnerIn"];
export type PartnerChanges = Schemas["PartnerPatch"];
export type PartnerPayout = Schemas["PayoutOut"];
export type PartnerPayoutIn = Schemas["PayoutIn"];
export const createPartner = (body: PartnerCreate) =>
  adminApi("post", "/api/admin/partners", { body, init: NO_STORE });
export const updatePartner = (id: number, body: PartnerChanges) =>
  adminApi("patch", "/api/admin/partners/{partner_id}", {
    path: { partner_id: id }, body, init: NO_STORE,
  });
export const listPartnerPayouts = (id: number) =>
  adminApi("get", "/api/admin/partners/{partner_id}/payouts", {
    path: { partner_id: id }, init: NO_STORE,
  });
export const addPartnerPayout = (id: number, body: PartnerPayoutIn) =>
  adminApi("post", "/api/admin/partners/{partner_id}/payouts", {
    path: { partner_id: id }, body, init: NO_STORE,
  });
export const deletePartnerPayout = (id: number, payoutId: string) =>
  adminApi("delete", "/api/admin/partners/{partner_id}/payouts/{payout_id}", {
    path: { partner_id: id, payout_id: payoutId }, init: NO_STORE,
  });

// Шаблоны
export const listTemplates = () =>
  adminApi("get", "/api/admin/templates", { init: NO_STORE }) as Promise<ApiResult<Template[]>>;
export const createTemplate = (d: TemplateFields = {}) =>
  adminApi("post", "/api/admin/templates", { body: d, init: NO_STORE }) as Promise<ApiResult<Template>>;
export const updateTemplate = (id: number, d: TemplateFields) =>
  adminApi("patch", "/api/admin/templates/{template_id}", {
    path: { template_id: id }, body: d, init: NO_STORE,
  }) as Promise<ApiResult<Template>>;
export const deleteTemplate = (id: number) =>
  adminApi("delete", "/api/admin/templates/{template_id}", { path: { template_id: id }, init: NO_STORE });
/** Какой промпт уйдёт в генерацию с сохранёнными данными примера шаблона. */
export const previewPrompt = (id: number) =>
  adminApi("post", "/api/admin/templates/{template_id}/preview", { path: { template_id: id }, init: NO_STORE });
/** Поля клиента и длительность, которые получатся из промта (или что в нём не так). */
export type PromptContract = Omit<Schemas["ContractOut"], "fields"> & { fields: ProductField[] };
export type ContractRecipe = Omit<Schemas["ContractIn"], "prompt">;
export const promptContract = (prompt: string, recipe: ContractRecipe) =>
  adminApi("post", "/api/admin/prompt-contract", { body: { prompt, ...recipe }, init: NO_STORE }) as Promise<
    ApiResult<PromptContract>
  >;
export const studioState = () => adminApi("get", "/api/admin/studio", { init: NO_STORE });

const EXAMPLE_MAX_BYTES = 200 * 1024 * 1024;

/** Создаёт выключенный товар из загруженного примера и удаляет шаблон. */
export async function publishExample(templateId: number, file: File): Promise<ApiResult<AdminProduct>> {
  if (file.size > EXAMPLE_MAX_BYTES) {
    return { ok: false as const, message: "Файл больше 200 МБ — возьмите файл поменьше.", status: 422, code: "example_too_large" };
  }
  const body = new FormData();
  body.append("file", file);
  return postForm(adminFeedback, "/api/admin/templates/{template_id}/example", body, {
    path: { template_id: templateId },
  }) as Promise<ApiResult<AdminProduct>>;
}

/** Проверка готового товара тем же конвейером, что у покупателя, без оплаты через Robokassa. */
export const createProductCheck = (
  productId: number,
  photoInputs: Record<string, string[]>,
  inputs: Record<string, string>,
  requestId: string,
) =>
  adminApi("post", "/api/admin/products/{product_id}/checks", {
    path: { product_id: productId },
    body: { photo_inputs: photoInputs, inputs, request_id: requestId },
    init: NO_STORE,
  }) as Promise<ApiResult<AdminGenerationDetail>>;

export const listProductChecks = (productId: number) =>
  adminApi("get", "/api/admin/products/{product_id}/checks", {
    path: { product_id: productId },
    init: NO_STORE,
  }) as Promise<ApiResult<AdminGenerationDetail[]>>;

/** Генерация по шаблону в его текущем виде; удачная создаёт выключенное видео и удаляет шаблон. */
export async function createRun(
  templateId: number,
  photoInputs: Record<string, string[]>,
  requestId: string,
): Promise<ApiResult<StudioRun>> {
  return adminApi("post", "/api/admin/templates/{template_id}/runs", {
    path: { template_id: templateId },
    body: {
      photo_inputs: photoInputs,
      request_id: requestId,
    },
    init: NO_STORE,
  });
}

/** Удаляет завершённую генерацию (в том числе с ошибкой); шаблон не трогает. */
export const deleteRun = (id: string) =>
  adminApi("delete", "/api/admin/studio/runs/{run_id}", { path: { run_id: id }, init: NO_STORE });
export const runVideoUrl = (id: string) =>
  `/api/admin/studio/runs/${id}/video`;
/** Та же ссылка, но браузер сохранит файл, а не откроет его. */
export const downloadUrl = (url: string) => `${url}${url.includes("?") ? "&" : "?"}download=true`;
export const runFrameUrl = (id: string) =>
  `/api/admin/studio/runs/${id}/frame`;

export type AdminPage<T> = { items: T[]; total: number; limit: number; offset: number };
export type AdminSummary = Schemas["Summary"];
export type AdminUser = Schemas["UserRow"];
export type AdminPayment = Schemas["PaymentRow"];
export type RefundReason = Schemas["RefundIn"]["reason"];
export type AdminRefund = Schemas["RefundOut"];
/** Повтор безопасен: сервер не создаёт второй возврат по заказу. */
export const refundOrder = (orderId: string, reason: NonNullable<RefundReason>) =>
  adminApi("post", "/api/admin/orders/{order_id}/refund", { path: { order_id: orderId }, body: { reason }, init: NO_STORE });
export type ReceiptsGate = {
  ready: boolean;
  missing: string[];
};
export type NalogStatus = {
  configured: boolean;
  status: string;
  inn_masked: string | null;
  token_expire_in: string | null;
  formation: ReceiptsGate;
  delivery: ReceiptsGate;
};
/** GET-отчёты админки: путь из контракта, ответ — тип этого пути. */
export type AdminGetPath = Extract<ApiPath<"get">, `/api/admin/${string}`>;
export const adminGet = <P extends AdminGetPath>(path: P, query?: Record<string, string>) =>
  (adminApi as (m: "get", p: string, a: object) => Promise<ApiResult<unknown>>)(
    "get", path, { query, init: NO_STORE },
  ) as Promise<ApiResult<ApiResponse<"get", P>>>;
/** В контракте /nalog описан как словарь: форму ответа фиксирует NalogStatus. */
export const nalogStatus = () =>
  adminApi("get", "/api/admin/nalog", { init: NO_STORE }) as Promise<ApiResult<NalogStatus>>;
export const connectNalog = () => adminApi("post", "/api/admin/nalog/connect", { init: NO_STORE });

export function rub(value: number): string {
  return `${value.toLocaleString("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ₽`;
}

/** Все модели RouterAI, годные для товаров, с возможностями и прайсом из каталога. */

export type AdminPromo = {
  id: string;
  code: string;
  note: string;
  price_rub: number;
  is_active: boolean;
  created_at: string;
  paid_orders: number;
};
export const listPromos = () =>
  adminApi("get", "/api/admin/promo-codes", { init: NO_STORE }) as Promise<ApiResult<AdminPromo[]>>;
export const createPromo = (body: { code: string; note: string; price_rub: number }) =>
  adminApi("post", "/api/admin/promo-codes", { body, init: NO_STORE }) as Promise<ApiResult<AdminPromo>>;
export const updatePromo = (
  id: string,
  body: { note?: string; price_rub?: number; is_active?: boolean },
) =>
  adminApi("patch", "/api/admin/promo-codes/{promo_id}", { path: { promo_id: id }, body, init: NO_STORE }) as Promise<ApiResult<AdminPromo>>;
export const setUserFreeAccess = (userId: string, free_access: boolean) =>
  adminApi("patch", "/api/admin/users/{user_id}/free-access", {
    path: { user_id: userId },
    body: { free_access },
    init: NO_STORE,
  }) as Promise<ApiResult<{ id: string; email: string; free_access: boolean }>>;
