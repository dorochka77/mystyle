// Admin controls use the same primitives as public forms.
export {
  formInput as input,
  compactButton as btn,
  compactOutlineButton as btnGhost,
} from "@/shared/ui/styles";

/** Поле поиска в навбаре: на узком экране на всю строку, шире — фиксированной ширины. */
export const toolbarInput = "form-control w-full bg-card px-3 py-2 text-sm sm:w-56!";
/** Выпадающий список в навбаре: на узком экране на всю строку, шире — по содержимому. */
export const toolbarSelect = "form-control w-full bg-card py-2 pr-3 pl-3 text-sm sm:w-auto! sm:min-w-36";
/** Отступы страницы для форм, карточек и деталей. Списки и таблицы идут без отступов, впритык к навбару. */
export const pagePad = "px-page-gutter py-6 lg:px-8";
/** Горизонтальный отступ края: первая и последняя колонка таблицы, строки списков. */
export const edgeX = "px-page-gutter lg:px-8";
