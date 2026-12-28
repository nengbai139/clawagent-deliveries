class VisitLog < ApplicationRecord
  belongs_to :member

  validates_presence_of :source, :visited_at
  validates_uniqueness_of :visited_at, scope: %i[member_id source]
end
