-- An Org page as Markdown: its title is the first heading, and its links lead to the other
-- Markdown pages.

local function markdown(target)
  local page, place = target:gsub("^file:", ""):match("^(.*)%.org:?:?(.*)$")
  if not page then
    return target
  end
  return page .. ".md" .. (place:match("^#") and place or "")
end

function Link(link)
  if not link.target:match("^%a[%w+.-]*://") then
    link.target = markdown(link.target)
  end
  return link
end

function Header(header)
  header.level = header.level + 1
  return header
end

function Pandoc(page)
  local own = page.blocks:filter(function(block) return block.t ~= "RawBlock" end)
  if #own > 0 and page.meta.title then
    own:insert(1, pandoc.Header(1, pandoc.utils.blocks_to_inlines({ pandoc.Plain(page.meta.title) })))
  end
  return pandoc.Pandoc(own)
end
