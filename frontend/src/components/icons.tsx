"use client";

// Every icon in the app comes from Hugeicons (https://hugeicons.com), through this one file.
// To add an icon: pick it on hugeicons.com, import it from @hugeicons/core-free-icons, and export
// it here with icon(). Screens import from "@/components/icons", never from the icon package.
import {
  Add01Icon,
  Alert02Icon,
  AlertCircleIcon,
  ArrowDown01Icon,
  ArrowDown02Icon,
  ArrowLeft02Icon,
  ArrowRight01Icon,
  ArrowRight02Icon,
  ArrowUp01Icon,
  ArrowUp02Icon,
  Attachment01Icon,
  Award01Icon,
  BookOpen01Icon,
  Calendar03Icon,
  Cancel01Icon,
  CancelCircleIcon,
  CheckmarkCircle02Icon,
  Delete02Icon,
  File01Icon,
  FileUploadIcon,
  Flag02Icon,
  FolderDownloadIcon,
  InfinityIcon,
  InformationCircleIcon,
  LanguageSkillIcon,
  LeftToRightListNumberIcon,
  Link01Icon,
  LinkSquare02Icon,
  Loading03Icon,
  Logout03Icon,
  Menu01Icon,
  Message01Icon,
  Notification03Icon,
  PencilEdit02Icon,
  PlayCircleIcon,
  Refresh01Icon,
  Search01Icon,
  SentIcon,
  ShuffleIcon,
  SmartPhone01Icon,
  SparklesIcon,
  SquareLock02Icon,
  TaskDone01Icon,
  Tick02Icon,
  Timer02Icon,
  UserAdd01Icon,
  UserGroupIcon,
  UserIcon,
  ViewIcon,
  ViewOffIcon,
  Wrench01Icon,
} from "@hugeicons/core-free-icons";
import { HugeiconsIcon, type HugeiconsIconProps, type IconSvgElement } from "@hugeicons/react";

export type IconProps = Omit<HugeiconsIconProps, "icon">;

/** Size comes from the `size-*` class (or the button's default), colour from the text colour. */
function icon(svg: IconSvgElement) {
  return function Icon({ strokeWidth = 1.75, ...props }: IconProps) {
    return <HugeiconsIcon icon={svg} strokeWidth={strokeWidth} aria-hidden="true" {...props} />;
  };
}

export const ArrowDown = icon(ArrowDown02Icon);
export const ArrowLeft = icon(ArrowLeft02Icon);
export const ArrowRight = icon(ArrowRight02Icon);
export const ArrowUp = icon(ArrowUp02Icon);
export const Award = icon(Award01Icon);
export const Bell = icon(Notification03Icon);
export const BookOpen = icon(BookOpen01Icon);
export const CalendarClock = icon(Calendar03Icon);
export const Check = icon(Tick02Icon);
export const CircleAlert = icon(AlertCircleIcon);
export const CircleCheck = icon(CheckmarkCircle02Icon);
export const CircleX = icon(CancelCircleIcon);
export const ClipboardCheck = icon(TaskDone01Icon);
export const ExternalLink = icon(LinkSquare02Icon);
export const Eye = icon(ViewIcon);
export const EyeOff = icon(ViewOffIcon);
export const FileText = icon(File01Icon);
export const FileUp = icon(FileUploadIcon);
export const Flag = icon(Flag02Icon);
export const FolderDown = icon(FolderDownloadIcon);
export const Infinity = icon(InfinityIcon);
export const Languages = icon(LanguageSkillIcon);
export const Link2 = icon(Link01Icon);
export const ListOrdered = icon(LeftToRightListNumberIcon);
export const Loader2 = icon(Loading03Icon);
export const Lock = icon(SquareLock02Icon);
export const LogOut = icon(Logout03Icon);
export const Menu = icon(Menu01Icon);
export const MessageCircle = icon(Message01Icon);
export const Paperclip = icon(Attachment01Icon);
export const Pencil = icon(PencilEdit02Icon);
export const PlayCircle = icon(PlayCircleIcon);
export const Plus = icon(Add01Icon);
export const RotateCcw = icon(Refresh01Icon);
export const Search = icon(Search01Icon);
export const Send = icon(SentIcon);
export const Shuffle = icon(ShuffleIcon);
export const Smartphone = icon(SmartPhone01Icon);
export const Sparkles = icon(SparklesIcon);
export const Timer = icon(Timer02Icon);
export const Trash2 = icon(Delete02Icon);
export const UserPlus = icon(UserAdd01Icon);
export const UserRound = icon(UserIcon);
export const Users = icon(UserGroupIcon);
export const Wrench = icon(Wrench01Icon);
export const X = icon(Cancel01Icon);

// Names the shadcn/ui components import.
export const CheckIcon = Check;
export const ChevronDownIcon = icon(ArrowDown01Icon);
export const ChevronRightIcon = icon(ArrowRight01Icon);
export const ChevronUpIcon = icon(ArrowUp01Icon);
export const CircleCheckIcon = CircleCheck;
export const InfoIcon = icon(InformationCircleIcon);
export const Loader2Icon = Loader2;
export const OctagonXIcon = CircleX;
export const TriangleAlertIcon = icon(Alert02Icon);
export const XIcon = X;
